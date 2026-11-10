from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from django.test import SimpleTestCase

from lab_ci.report import collect, junit


class ClientReportTests(SimpleTestCase):
    def test_incomplete_download_retains_failed_outcome(self):
        class CorruptDownload:
            def report(self, job_id, execution_id):
                return {"schema_version": 1, "job_id": job_id, "execution_id": execution_id,
                        "runner": {"outcome": "FAIL"},
                        "outputs": [{"name": "run/report.txt", "id": "output", "size": 4, "sha256": "0" * 64}]}

            def output(self, output_id, maximum):
                return b"bad!"

        with TemporaryDirectory() as directory:
            root = Path(directory)
            result = collect(CorruptDownload(), root, {"job_id": "job", "execution_id": "execution",
                             "outcome": "FAIL", "exit_code": 1})
            self.assertFalse(result["collection_complete"])
            self.assertEqual((result["outcome"], result["exit_code"]), ("FAIL", 1))
            self.assertFalse((root / "run-report.txt").exists())
            self.assertEqual(ElementTree.parse(root / "junit.xml").getroot().get("failures"), "1")

    def test_junit_distinguishes_timeout_and_cancelled_from_assertion_failure(self):
        timeout = ElementTree.fromstring(junit({"outcome": "TIMEOUT"}, ""))
        cancelled = ElementTree.fromstring(junit({"outcome": "CANCELLED"}, ""))
        self.assertEqual((timeout.get("failures"), timeout.get("errors")), ("0", "1"))
        self.assertEqual((cancelled.get("errors"), cancelled.get("skipped")), ("0", "1"))
