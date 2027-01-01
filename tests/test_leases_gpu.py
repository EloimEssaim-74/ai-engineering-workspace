import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from platformctl.errors import PlatformError
from platformctl.gpu import acquire_gpu, parse_gpu_csv
from platformctl.leases import acquire_ports
from platformctl.state import LeaseStore


def free_checker(_port):
    return True, "free"


class PortLeaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "leases.sqlite3"
        self.store = LeaseStore(self.db)
        self.pool = {"start": 18000, "end": 18005}

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def acquire(self, **kwargs):
        params = dict(
            port_pool=self.pool,
            project="P04",
            task="t1",
            purpose="unit",
            owner="owner-a",
            ttl_seconds=3600,
            checker=free_checker,
        )
        params.update(kwargs)
        return acquire_ports(self.store, **params)

    def test_skips_busy_and_leased_ports(self):
        def busy_18000(port):
            return (False, "test-busy") if port == 18000 else (True, "free")

        first = self.acquire(count=1, preferred=[18000, 18001], checker=busy_18000)
        self.assertEqual([item["resource"] for item in first], ["18001"])
        second = self.acquire(count=1, preferred=[18001, 18002])
        self.assertEqual([item["resource"] for item in second], ["18002"])
        active = self.store.list_leases(kind="port", active_only=True)
        self.assertEqual(sorted(item["resource"] for item in active), ["18001", "18002"])

    def test_rollback_when_not_enough_ports(self):
        with self.assertRaises(PlatformError):
            self.acquire(count=2, checker=lambda _p: (False, "occupied"))
        self.assertEqual(self.store.list_leases(active_only=False), [])

    def test_release_checks_owner_and_cannot_repeat(self):
        lease = self.acquire()[0]
        with self.assertRaises(PlatformError):
            self.store.release(lease["id"], owner="intruder")
        released = self.store.release(lease["id"], owner="owner-a")
        self.assertEqual(released["status"], "released")
        with self.assertRaises(PlatformError):
            self.store.release(lease["id"], owner="owner-a")

    def test_expired_lease_is_not_reused(self):
        now = datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc)
        first = self.acquire(count=1, ttl_seconds=60, now=now)[0]
        later = now + timedelta(minutes=5)
        listed = self.store.list_leases(kind="port", active_only=True, now=later)
        self.assertTrue(listed[0]["expired"])
        second = self.acquire(count=1, now=later)[0]
        self.assertNotEqual(first["resource"], second["resource"])
        active = self.store.list_leases(kind="port", active_only=True, now=later)
        self.assertEqual(len(active), 2)
        self.assertTrue(any(item["expired"] for item in active))

    def test_concurrent_acquire_without_duplicates(self):
        db = Path(self.tmp.name) / "concurrent.sqlite3"
        probe = LeaseStore(db)
        probe.close()
        pool = {"start": 19000, "end": 19005}
        barrier = threading.Barrier(6)

        def worker(_index):
            store = LeaseStore(db)
            try:
                barrier.wait(timeout=10)
                return acquire_ports(
                    store,
                    pool,
                    project="P05",
                    task="parallel",
                    purpose="concurrency",
                    owner="owner-a",
                    ttl_seconds=300,
                    count=1,
                    checker=free_checker,
                )[0]
            finally:
                store.close()

        with ThreadPoolExecutor(max_workers=6) as executor:
            acquired = list(executor.map(worker, range(6)))
        resources = [item["resource"] for item in acquired]
        self.assertEqual(len(resources), 6)
        self.assertEqual(len(set(resources)), 6)
        verify = LeaseStore(db)
        try:
            active = verify.list_leases(kind="port", active_only=True)
            self.assertEqual(len(active), 6)
            self.assertEqual({item["resource"] for item in active}, set(resources))
        finally:
            verify.close()


class GpuLeaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = LeaseStore(Path(self.tmp.name) / "gpu.sqlite3")

        def query():
            return [
                {
                    "index": 0,
                    "name": "Test GPU",
                    "memory_total_mib": 10000,
                    "memory_used_mib": 2000,
                    "utilization_gpu": 5,
                }
            ]

        self.query = query

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def acquire(self, **kwargs):
        params = dict(
            project="P05",
            task="train",
            purpose="unit",
            owner="owner-a",
            memory_mb=4000,
            query_fn=self.query,
        )
        params.update(kwargs)
        return acquire_gpu(self.store, **params)

    def test_parse_nvidia_smi_csv(self):
        parsed = parse_gpu_csv("0, NVIDIA GeForce RTX 5070 Ti Laptop GPU, 12227, 3519, 2\n")
        self.assertEqual(parsed[0]["index"], 0)
        self.assertEqual(parsed[0]["memory_total_mib"], 12227)
        self.assertEqual(parsed[0]["memory_used_mib"], 3519)
        self.assertIn("RTX 5070", parsed[0]["name"])

    def test_free_memory_and_index_checks(self):
        with self.assertRaises(PlatformError):
            self.acquire(memory_mb=9000)
        with self.assertRaises(PlatformError):
            self.acquire(gpu_index=9)
        self.assertEqual(self.store.list_leases(active_only=True), [])

    def test_exclusive_blocks_other_exclusive(self):
        first = self.acquire(memory_mb=6000, exclusive=True)
        self.assertEqual(first["metadata"]["policy"], "exclusive")
        with self.assertRaises(PlatformError):
            self.acquire(memory_mb=1000, exclusive=True)
        self.store.release(first["id"])
        second = self.acquire(memory_mb=6000, exclusive=True)
        self.assertEqual(second["status"], "active")

    def test_shared_budget_and_exclusive_conflict(self):
        first = self.acquire(memory_mb=3000, exclusive=False)
        second = self.acquire(memory_mb=4000, exclusive=False)
        self.assertEqual(second["metadata"]["policy"], "shared")
        with self.assertRaises(PlatformError):
            self.acquire(memory_mb=2000, exclusive=False)
        with self.assertRaises(PlatformError):
            self.acquire(memory_mb=1000, exclusive=True)
        self.store.release(first["id"])
        third = self.acquire(memory_mb=2000, exclusive=False)
        self.assertEqual(third["amount"], 2000)

    def test_expired_gpu_lease_keeps_blocking_until_released(self):
        now = datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc)
        lease = self.acquire(memory_mb=4000, exclusive=True, ttl_seconds=60, now=now)
        listed = self.store.list_leases(kind="gpu", active_only=True, now=now + timedelta(hours=1))
        self.assertTrue(listed[0]["expired"])
        with self.assertRaises(PlatformError):
            self.acquire(memory_mb=1000, exclusive=False, now=now + timedelta(hours=1))
        self.store.release(lease["id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
