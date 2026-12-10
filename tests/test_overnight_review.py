"""Short checks cannot establish an eight-hour pass; cancellation stops new IO."""
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from scripts.overnight_review import limits, review, ROOT


class PolicyTests(unittest.TestCase):
    def test_duration_cadence_and_total_io_are_bounded(self):
        for duration, interval in ((0, 1), (28801, 60), (float('nan'), 60), (True, 1), (28800, 1), (10, 0)):
            with self.subTest(duration=duration, interval=interval), self.assertRaises(ValueError):
                limits(duration, interval)
        limits(28800, 60)


@unittest.skipUnless(os.name == 'nt', 'Actual Windows Job Object and directory IO.')
class ActualReviewTests(unittest.TestCase):
    def setUp(self):
        self.runtime = tempfile.TemporaryDirectory(prefix='m5-soak-check-', dir=ROOT / '.local')
        self.addCleanup(self.runtime.cleanup)
        self.output = Path(self.runtime.name) / 'run'

    def test_short_real_io_pass_is_not_an_overnight_pass(self):
        result = review(self.output, 2, 1)
        self.assertEqual(result['state'], 'PASS')
        self.assertEqual(result['checks_passed'], 2)
        self.assertGreaterEqual(result['elapsed_seconds'], 2)
        self.assertFalse(result['overnight_gate_passed'])
        self.assertGreater(result['runner_peak_working_set_bytes'], 0)
        self.assertGreater(result['worker_peak_committed_bytes'], 0)
        self.assertEqual([p.name for p in (self.output / 'storage').iterdir()], ['.hvl-storage-root.json'])
        for line in (self.output / 'samples.jsonl').read_text().splitlines():
            self.assertEqual(json.loads(line)['process_basis'], 'WINDOWS_JOB_EMPTY')

    def test_operator_stop_cannot_report_pass(self):
        timer = threading.Timer(.4, lambda: (self.output / 'STOP').touch())
        timer.start()
        self.addCleanup(timer.join)
        result = review(self.output, 10, 2)
        self.assertEqual(result['state'], 'CANCELLED')
        self.assertFalse(result['overnight_gate_passed'])
        self.assertEqual(result['cleanup_status'], 'COMPLETE')
        self.assertLessEqual(result['checks_passed'], 1)
        self.assertEqual([p.name for p in (self.output / 'storage').iterdir()], ['.hvl-storage-root.json'])

    def test_interrupt_never_claims_confirmed_cleanup(self):
        with patch('scripts.overnight_review.one_check', side_effect=KeyboardInterrupt):
            result = review(self.output, 2, 1)
        self.assertEqual(result['state'], 'CANCELLED')
        self.assertEqual(result['cleanup_status'], 'REVIEW_REQUIRED')
        self.assertFalse(result['overnight_gate_passed'])


if __name__ == '__main__':
    unittest.main()
