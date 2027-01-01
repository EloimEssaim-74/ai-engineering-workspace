import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from platformctl.docker import (
    COMPOSE_FILE,
    compose_base_args,
    stack_connections,
    stack_down,
    stack_up,
    write_env_file,
)
from platformctl.errors import PlatformError
from platformctl.state import LeaseStore
from platformctl.toolchain import doctor


class ToolchainDoctorTests(unittest.TestCase):
    def _write_config(self, root, extra_files=None):
        config_dir = root / "config"
        config_dir.mkdir()
        cfg = {
            "schema": 1,
            "tools": [
                {"id": "fake-tool", "command": "fake", "args": ["--version"], "projects": ["T01"]}
            ],
            "projects": {
                "T01": {
                    "name": "temp",
                    "root": str(root),
                    "interpreter": {"path": str(Path(sys.executable).resolve())},
                    "files": extra_files or [],
                }
            },
        }
        (config_dir / "projects.json").write_text(json.dumps(cfg), encoding="utf-8")
        return config_dir

    def _probe_ok(self, command, args, require_stdout=False, timeout=20):
        return {"ok": True, "detail": "fake 1.0"}

    def test_doctor_ok_with_absolute_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_dir = self._write_config(root)
            result = doctor(projects=["T01"], config_dir=config_dir, probe_fn=self._probe_ok)
            self.assertTrue(result["ok"])
            ids = {check["id"]: check["ok"] for check in result["checks"]}
            self.assertTrue(ids["T01:root"])
            self.assertTrue(ids["T01:interpreter"])
            self.assertTrue(ids["fake-tool"])

    def test_doctor_reports_missing_file_and_unknown_project(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_dir = self._write_config(root, extra_files=["missing.lock"])
            result = doctor(projects=["T01"], config_dir=config_dir, probe_fn=self._probe_ok)
            self.assertFalse(result["ok"])
            check = next(item for item in result["checks"] if item["id"] == "T01:file:missing.lock")
            self.assertFalse(check["ok"])
            with self.assertRaises(PlatformError):
                doctor(projects=["NOPE"], config_dir=config_dir, probe_fn=self._probe_ok)

    def test_optional_tool_failure_does_not_fail_overall(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_dir = self._write_config(root)
            cfg = json.loads((config_dir / "projects.json").read_text(encoding="utf-8"))
            cfg["tools"][0]["optional"] = True
            (config_dir / "projects.json").write_text(json.dumps(cfg), encoding="utf-8")
            result = doctor(
                projects=["T01"],
                config_dir=config_dir,
                probe_fn=lambda *a, **k: {"ok": False, "detail": "missing optional"},
            )
            self.assertTrue(result["ok"])
            self.assertFalse(result["checks"][0]["ok"])
            self.assertFalse(result["checks"][0]["required"])


class ComposeDefinitionTests(unittest.TestCase):
    def test_parallel_compose_is_parameterized_and_has_no_fixed_names(self):
        text = COMPOSE_FILE.read_text(encoding="utf-8")
        self.assertNotIn("container_name", text)
        self.assertNotIn("c00-project-repo", text)
        self.assertIn("COMPOSE_PROJECT_NAME", text)
        for key in ("POSTGRES_PORT", "REDIS_PORT", "QDRANT_HTTP_PORT", "QDRANT_GRPC_PORT", "POSTGRES_PASSWORD"):
            self.assertIn(f"${{{key}:?", text)

    @unittest.skipUnless(shutil.which("docker"), "docker CLI 未安装")
    def test_compose_config_renders_without_daemon(self):
        with tempfile.TemporaryDirectory() as temp:
            env_file = Path(temp) / "compose.env"
            write_env_file(
                env_file,
                {
                    "COMPOSE_PROJECT_NAME": "plat-unittest",
                    "POSTGRES_USER": "app",
                    "POSTGRES_PASSWORD": "unit-test-password",
                    "POSTGRES_DB": "app",
                    "POSTGRES_PORT": "18111",
                    "REDIS_PORT": "18112",
                    "QDRANT_HTTP_PORT": "18113",
                    "QDRANT_GRPC_PORT": "18114",
                },
            )
            args = ["docker", "compose", "-f", str(COMPOSE_FILE), "-p", "plat-unittest", "--env-file", str(env_file), "config"]
            result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("plat-unittest", result.stdout)
            self.assertIn("127.0.0.1", result.stdout)
            self.assertIn("18111", result.stdout)
            self.assertIn("18114", result.stdout)


class StackLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = LeaseStore(self.root / "leases.sqlite3")
        self.resources = {"port_pool": {"start": 18200, "end": 18210}}
        self.calls = []

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def runner(self, args, **kwargs):
        self.calls.append(list(args))
        if args[:2] == ["docker", "info"]:
            return SimpleNamespace(returncode=0, stdout="29.5.3\n", stderr="")
        return SimpleNamespace(returncode=0, stdout="ok\n", stderr="")

    def test_stack_up_down_isolated_ports_env_and_volumes(self):
        now = datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc)
        lease = stack_up(
            self.store,
            self.resources,
            project="P04",
            task="db-m01",
            run_id="run-001",
            owner="owner-a",
            state_dir=self.root / "runtime",
            runner=self.runner,
            checker=lambda _p: (True, "free"),
            now=now,
        )
        self.assertEqual(lease["kind"], "stack")
        self.assertTrue(lease["metadata"]["compose_project"].startswith("plat-stack-"))
        env_file = Path(lease["metadata"]["env_file"])
        self.assertTrue(env_file.is_file())
        env_text = env_file.read_text(encoding="utf-8")
        self.assertIn("POSTGRES_PASSWORD=", env_text)
        self.assertNotIn("POSTGRES_PASSWORD", json.dumps(lease["metadata"]))
        port_leases = self.store.list_leases(kind="port", active_only=True)
        self.assertEqual(len(port_leases), 4)
        ports = lease["metadata"]["ports"]
        self.assertEqual(
            set(ports),
            {"postgres", "redis", "qdrant_http", "qdrant_grpc"},
        )
        connections = stack_connections(lease)
        self.assertIn(f"127.0.0.1:{ports['postgres']}", connections["database_url"])
        self.assertIn("POSTGRES_PASSWORD=", env_text)
        password = next(
            line.split("=", 1)[1] for line in env_text.splitlines() if line.startswith("POSTGRES_PASSWORD=")
        )
        self.assertIn(password, connections["database_url"])
        self.assertEqual(lease["metadata"]["cache_prefix"], "P04:db-m01:run-001:")
        self.assertEqual(self.calls[0][:2], ["docker", "info"])
        self.assertIn("up", self.calls[1])
        self.assertIn("-d", self.calls[1])
        self.assertIn("--wait", self.calls[1])

        result = stack_down(self.store, lease["id"], owner="owner-a", runner=self.runner)
        self.assertEqual(result["lease"]["status"], "released")
        self.assertEqual(len(result["released_ports"]), 4)
        self.assertIn("down", self.calls[-1])
        self.assertIn("--remove-orphans", self.calls[-1])
        self.assertEqual(self.store.list_leases(active_only=True), [])
        self.assertFalse(env_file.exists())

    def test_daemon_unavailable_leaves_no_lease(self):
        def runner(args, **kwargs):
            if args[:2] == ["docker", "info"]:
                return SimpleNamespace(returncode=1, stdout="", stderr="daemon not running")
            raise AssertionError("daemon 检查失败后不应再调用 compose")

        with self.assertRaises(PlatformError):
            stack_up(
                self.store,
                self.resources,
                project="P04",
                task="t",
                run_id="r",
                owner="owner-a",
                state_dir=self.root / "runtime",
                runner=runner,
                checker=lambda _p: (True, "free"),
            )
        self.assertEqual(self.store.list_leases(active_only=False), [])

    def test_compose_failure_cleans_ports_env_and_marks_down(self):
        def runner(args, **kwargs):
            self.calls.append(list(args))
            if args[:2] == ["docker", "info"]:
                return SimpleNamespace(returncode=0, stdout="29.5.3\n", stderr="")
            if "up" in args:
                return SimpleNamespace(returncode=1, stdout="", stderr="boom-up")
            if "down" in args:
                return SimpleNamespace(returncode=0, stdout="", stderr="")
            raise AssertionError(args)

        with self.assertRaises(PlatformError):
            stack_up(
                self.store,
                self.resources,
                project="P04",
                task="t",
                run_id="r",
                owner="owner-a",
                state_dir=self.root / "runtime",
                runner=runner,
                checker=lambda _p: (True, "free"),
            )
        self.assertEqual(self.store.list_leases(active_only=True), [])
        self.assertTrue(any("down" in call for call in self.calls))
        stack_dir = self.root / "runtime" / "stacks"
        self.assertFalse(stack_dir.exists() and any(stack_dir.iterdir()))

    def test_env_write_failure_cleans_ports_without_compose(self):
        def runner(args, **kwargs):
            self.calls.append(list(args))
            if args[:2] == ["docker", "info"]:
                return SimpleNamespace(returncode=0, stdout="29.5.3\n", stderr="")
            raise AssertionError("环境文件写入失败后不应调用 compose")

        blocker = self.root / "blocked"
        blocker.write_text("not a directory", encoding="utf-8")
        with self.assertRaises(PlatformError):
            stack_up(
                self.store,
                self.resources,
                project="P04",
                task="t",
                run_id="r",
                owner="owner-a",
                state_dir=blocker / "runtime",
                runner=runner,
                checker=lambda _p: (True, "free"),
            )
        self.assertEqual(self.store.list_leases(active_only=True), [])
        self.assertEqual(len(self.calls), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
