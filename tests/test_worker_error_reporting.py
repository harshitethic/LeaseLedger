from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from leaseledger import Store, Worker


class UnprintableError(Exception):
    def __str__(self):
        raise RuntimeError("broken exception formatter")


class WorkerErrorReportingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(Path(self.temp.name) / "worker.db")

    def run_failure(self, error, *, max_attempts=2):
        job = self.store.enqueue("task", {}, max_attempts=max_attempts)

        def handler(_):
            raise error

        stats = Worker(self.store, handler, lease_seconds=3, backoff_seconds=60).run(
            max_jobs=1
        )
        self.assertEqual((stats.claimed, stats.failed, stats.stale), (1, 1, 0))
        state = self.store.get(job.job_id)
        self.assertEqual(state["attempts"], 1)
        self.assertEqual(state["status"], "queued" if max_attempts > 1 else "dead")
        return state["last_error"]

    def test_unprintable_exception_still_schedules_retry(self):
        reason = self.run_failure(UnprintableError())
        self.assertIn("UnprintableError", reason)
        self.assertIn("message unavailable", reason)

    def test_invalid_unicode_still_schedules_retry(self):
        reason = self.run_failure(ValueError("invalid \ud800 message"))
        self.assertIn("ValueError", reason)
        self.assertIn(r"\ud800", reason)
        reason.encode("utf-8")

    def test_failure_reason_remains_bounded_after_escaping(self):
        reason = self.run_failure(ValueError("\ud800" * 1000))
        self.assertLessEqual(len(reason), 500)
        reason.encode("utf-8")

    def test_unprintable_exception_on_final_attempt_is_dead(self):
        reason = self.run_failure(UnprintableError(), max_attempts=1)
        self.assertIn("UnprintableError", reason)


if __name__ == "__main__":
    unittest.main()
