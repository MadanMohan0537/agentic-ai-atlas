import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import orchestrate  # noqa: E402


def batch() -> list[dict]:
    return orchestrate.load_jsonl(ROOT / "data" / "batch.jsonl")


class Boom:
    def classify(self, text: str, prompt: str):
        raise RuntimeError("model down")


class Spam:
    def classify(self, text: str, prompt: str):
        return {"label": "spam", "confidence": 0.99}


class OrchestrateTests(unittest.TestCase):
    def test_sample_batch_routes_queues_and_finds_the_duplicate(self):
        report = orchestrate.run_batch(batch(), out_dir=None)
        self.assertEqual(report["status"], "completed")
        counts = report["counts"]
        self.assertEqual(counts["input"], 5)
        self.assertEqual(counts["intake_rejected"], 1)
        self.assertEqual(counts["classified"], 4)
        self.assertEqual(counts["auto_accepted"], 3)
        self.assertEqual(counts["queued_for_review"], 1)
        self.assertEqual(
            counts["input"], counts["intake_rejected"] + counts["classified"]
        )
        self.assertEqual(
            counts["classified"],
            counts["auto_accepted"] + counts["queued_for_review"],
        )
        exceptions = report["exceptions"]
        self.assertEqual(exceptions["intake_rejected"], ["e"])
        self.assertEqual(exceptions["queued_for_review"], ["c"])
        self.assertNotIn("e", report["validated_ids"])
        codes = {finding["code"] for finding in exceptions["quality_findings"]}
        self.assertIn("exact-duplicate", codes)
        self.assertNotIn("split-leakage", codes)

    def test_second_run_matches_bytes(self):
        out = ROOT / "out" / "rerun"
        first = orchestrate.run_batch(batch(), out_dir=out)
        path = out / "batch-07.json"
        before = path.read_bytes()
        second = orchestrate.run_batch(batch(), out_dir=out)
        self.assertEqual(first["status"], "completed")
        self.assertEqual(second["status"], "completed")
        self.assertEqual(path.read_bytes(), before)

    def test_classification_packet_is_narrow(self):
        report = orchestrate.run_batch(batch())
        classify = next(item for item in report["trace"] if item["stage"] == "classify")
        self.assertEqual(classify["packet_keys"], ["batch_id", "records", "threshold"])
        self.assertNotIn("dataset quality", classify["instruction"])
        validate = next(item for item in report["trace"] if item["stage"] == "validate")
        self.assertIn("dataset quality", validate["instruction"])
        self.assertNotEqual(classify["instruction"], validate["instruction"])

    def test_raising_client_stops_before_the_report(self):
        report = orchestrate.run_batch(batch(), client=Boom())
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["failed_stage"], "classify")
        self.assertNotIn("report", report["stages"])
        self.assertFalse(report["wrote"])

    def test_invalid_label_does_not_reach_validation(self):
        records = [{"id": "z", "text": "The brake lever is loose"}]
        report = orchestrate.run_batch(records, client=Spam(), batch_id="bad-label")
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["exceptions"]["invalid_output"], ["z"])
        self.assertNotIn("z", report["validated_ids"])

    def test_count_mismatch_does_not_overwrite_a_good_report(self):
        out = ROOT / "out" / "guard"
        out.mkdir(parents=True, exist_ok=True)
        path = out / "batch-07.json"
        path.write_text("previous-good-report\n", encoding="utf-8")
        report = orchestrate.run_batch(batch(), claimed_queued=0, recount=True, out_dir=out)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["reason"], "count-mismatch")
        self.assertFalse(report["wrote"])
        self.assertEqual(path.read_text(encoding="utf-8"), "previous-good-report\n")
        self.assertNotIn("report", report["stages"])

    def test_scoring_helpers_are_not_copied(self):
        source = (ROOT / "orchestrate.py").read_text(encoding="utf-8")
        self.assertNotIn("cohen_kappa", source)
        self.assertNotIn("def jaccard", source)

    def test_cli(self):
        out = ROOT / "out" / "cli"
        code = orchestrate.main(
            ["--batch", str(ROOT / "data" / "batch.jsonl"), "--out", str(out)]
        )
        self.assertEqual(code, 0)
        report = json.loads((out / "batch-07.json").read_text(encoding="utf-8"))
        self.assertEqual(report["counts"]["queued_for_review"], 1)


if __name__ == "__main__":
    unittest.main()
