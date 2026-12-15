"""Oversized integer inputs must fail at the API boundary."""

import tempfile
import unittest
from pathlib import Path

from leaseledger import Store, Worker


class NumericOverflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / "jobs.db")

    def test_invalid_durations_do_not_enqueue_or_claim(self):
        for value in (10**400, -(10**400)):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.store.enqueue("task", {}, delay=value)
                with self.assertRaises(ValueError):
                    self.store.claim("worker", lease_seconds=value)
        self.assertEqual(self.store.stats()["queued"], 0)

    def test_invalid_heartbeat_and_backoff_leave_lease_intact(self):
        job = self.store.enqueue("task", {})
        lease = self.store.claim("worker")
        for value in (10**400, -(10**400)):
            for method in (
                lambda: self.store.heartbeat(lease, extend_seconds=value),
                lambda: self.store.fail(lease, "error", base_delay=value),
                lambda: self.store.fail(lease, "error", max_delay=value),
            ):
                with self.assertRaises(ValueError):
                    method()
        self.assertEqual(self.store.get(job.job_id)["status"], "leased")
        self.assertTrue(self.store.complete(lease))

    def test_invalid_worker_intervals_raise_value_error(self):
        for field in ("lease_seconds", "poll_seconds", "backoff_seconds"):
            for value in (10**400, -(10**400)):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    Worker(self.store, lambda _: None, **{field: value})

    def test_invalid_clock_does_not_create_job(self):
        self.store.clock = lambda: 10**400
        with self.assertRaises(ValueError):
            self.store.enqueue("task", {})
        self.assertEqual(self.store.stats()["queued"], 0)
