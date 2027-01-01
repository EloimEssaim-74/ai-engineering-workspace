import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from platformctl.docker import write_env_file
from platformctl.runner import run_profile
from platformctl.state import LeaseStore, to_iso, utcnow


PRINT_SCRIPT = """import os
for key in [
    "PLATFORM_PROJECT", "PLATFORM_TASK", "PLATFORM_RUN_ID", "PLATFORM_OUT_DIR",
    "PLATFORM_CACHE_PREFIX", "CACHE_PREFIX", "DATABASE_URL", "REDIS_URL",
    "QDRANT_URL", "QDRANT_GRPC_ADDRESS", "CUDA_VISIBLE_DEVICES",
    "PLATFORM_STACK_RUN_ID",
]:
    print(f"{key}={os.environ.get(key, '')}")
"""

FAIL_SCRIPT = """import sys
print("stderr-boom", file=sys.stderr)
sys.exit(3)
"""


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "ok.py").write_text(PRINT_SCRIPT, encoding="utf-8")
        (self.root / "fail.py").write_text(FAIL_SCRIPT, encoding="utf-8")
        config_dir = self.root / "config"
        config_dir.mkdir()
        self.config_dir = config_dir
        projects = {
            "schema": 1,
            "tools": [],
            "projects": {
                "T01": {
                    "name": "ok",
                    "root": str(self.root),
                    "interpreter": {"path": str(Path(sys.executable).resolve())},
                    "files": [],
                },
                "T02": {
                    "name": "fail",
                    "root": str(self.root),
                    "interpreter": {"path": str(Path(sys.executable).resolve())},
                    "files": [],
                },
                "T03": {
                    "name": "pending",
                    "root": str(self.root),
                    "interpreter": {"path": str(Path(sys.executable).resolve())},
                    "files": [],
                },
            },
        }
        (config_dir / "projects.json").write_text(json.dumps(projects), encoding="utf-8")
        profiles = {
            "schema": 1,
            "profiles": {
                "p": {
                    "projects": {
                        "T01": {
                            "status": "active",
                            "task": "ok-task",
                            "argv": ["-B", "-u", "ok.py"],
                            "timeout_seconds": 30,
                        },
                        "T02": {
                            "status": "active",
                            "task": "fail-task",
                            "argv": ["-B", "-u", "fail.py"],
                            "timeout_seconds": 30,
                        },
                        "T03": {"status": "pending", "reason": "later"},
                    }
                }
            },
        }
        (config_dir / "test-profiles.json").write_text(json.dumps(profiles), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parallel_failure_keeps_logs_meta_and_result(self):
        summary = run_profile(
            "p",
            projects=["T01", "T02"],
            jobs=2,
            out_root=self.root / "runs",
            config_dir=self.config_dir,
        )
        self.assertFalse(summary["ok"])
        by_project = {item["project"]: item for item in summary["projects"]}
        self.assertEqual(by_project["T01"]["status"], "passed")
        self.assertEqual(by_project["T02"]["status"], "failed")
        self.assertEqual(by_project["T02"]["returncode"], 3)
        ok_log = Path(by_project["T01"]["stdout_log"]).read_text(encoding="utf-8")
        self.assertIn("PLATFORM_PROJECT=T01", ok_log)
        self.assertIn("PLATFORM_TASK=ok-task", ok_log)
        self.assertIn("PLATFORM_CACHE_PREFIX=T01:ok-task:", ok_log)
        log_path = Path(by_project["T01"]["stdout_log"]).resolve()
        self.assertIn(self.root.resolve(), log_path.parents)
        fail_err = Path(by_project["T02"]["stderr_log"]).read_text(encoding="utf-8")
        self.assertIn("stderr-boom", fail_err)
        self.assertTrue(Path(by_project["T02"]["meta_path"]).is_file())
        result_file = Path(summary["run_root"]) / "result.json"
        self.assertTrue(result_file.is_file())
        self.assertFalse(json.loads(result_file.read_text(encoding="utf-8"))["ok"])

    def test_default_skips_pending_and_explicit_pending_fails(self):
        profiles_path = self.config_dir / "test-profiles.json"
        profiles = json.loads(profiles_path.read_text(encoding="utf-8"))
        profiles["profiles"]["p"]["projects"]["T02"] = {"status": "pending", "reason": "not yet"}
        profiles_path.write_text(json.dumps(profiles), encoding="utf-8")
        summary = run_profile(
            "p", projects=None, out_root=self.root / "runs", config_dir=self.config_dir
        )
        self.assertTrue(summary["ok"])
        self.assertEqual([item["project"] for item in summary["projects"]], ["T01"])
        self.assertEqual(
            summary["deferred"],
            [
                {"project": "T02", "reason": "not yet"},
                {"project": "T03", "reason": "later"},
            ],
        )

        explicit = run_profile(
            "p",
            projects=["T03"],
            out_root=self.root / "runs",
            config_dir=self.config_dir,
        )
        self.assertFalse(explicit["ok"])
        self.assertEqual(explicit["projects"][0]["status"], "pending")

    def test_lease_environment_injection(self):
        store = LeaseStore(self.root / "platform.sqlite3")
        try:
            env_file = self.root / "stack.env"
            write_env_file(
                env_file,
                {
                    "POSTGRES_PASSWORD": "secret-pass",
                    "PLATFORM_RUN_ID": "lease-run-1",
                },
            )
            now = utcnow()
            expires = to_iso(now.replace(year=now.year + 1))
            stack = store.insert_lease(
                {
                    "id": "stack-test1",
                    "kind": "stack",
                    "project": "T01",
                    "task": "ok-task",
                    "purpose": "unit",
                    "resource": "stack-test1",
                    "amount": 0,
                    "owner": "owner-a",
                    "created_at": to_iso(now),
                    "expires_at": expires,
                    "status": "active",
                    "metadata": {
                        "env_file": str(env_file),
                        "ports": {
                            "postgres": 18111,
                            "redis": 18112,
                            "qdrant_http": 18113,
                            "qdrant_grpc": 18114,
                        },
                        "postgres_user": "app",
                        "postgres_db": "app",
                        "cache_prefix": "T01:ok-task:lease-run-1:",
                    },
                }
            )
            gpu = store.insert_lease(
                {
                    "id": "gpu-test1",
                    "kind": "gpu",
                    "project": "T01",
                    "task": "ok-task",
                    "purpose": "unit",
                    "resource": "0",
                    "amount": 4096,
                    "owner": "owner-a",
                    "created_at": to_iso(now),
                    "expires_at": expires,
                    "status": "active",
                    "metadata": {"policy": "exclusive"},
                }
            )
            summary = run_profile(
                "p",
                projects=["T01"],
                out_root=self.root / "runs",
                config_dir=self.config_dir,
                leases=[stack, gpu],
            )
        finally:
            store.close()
        self.assertTrue(summary["ok"])
        log = Path(summary["projects"][0]["stdout_log"]).read_text(encoding="utf-8")
        self.assertIn("DATABASE_URL=postgresql://app:secret-pass@127.0.0.1:18111/app", log)
        self.assertIn("REDIS_URL=redis://127.0.0.1:18112/0", log)
        self.assertIn("QDRANT_URL=http://127.0.0.1:18113", log)
        self.assertIn("CACHE_PREFIX=T01:ok-task:lease-run-1:", log)
        self.assertIn("CUDA_VISIBLE_DEVICES=0", log)
        actual_run_id = summary["run_id"]
        self.assertIn(f"PLATFORM_RUN_ID={actual_run_id}", log)
        self.assertIn("PLATFORM_STACK_RUN_ID=lease-run-1", log)
        meta = json.loads(Path(summary["projects"][0]["meta_path"]).read_text(encoding="utf-8"))
        self.assertIn("DATABASE_URL", meta["injected_env_keys"])
        self.assertNotIn("secret-pass", json.dumps(meta))


if __name__ == "__main__":
    unittest.main(verbosity=2)
