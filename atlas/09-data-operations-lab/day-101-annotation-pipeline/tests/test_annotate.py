import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import annotate  # noqa: E402


def load(name: str) -> list[dict]:
    return annotate.load_jsonl(ROOT / "data" / name)


class AnnotateTests(unittest.TestCase):
    def setUp(self):
        self.records = load("records.jsonl")
        self.reviews = load("reviews.jsonl")
        self.decisions = annotate.annotate(self.records, annotate.DeterministicFallback())
        annotate.apply_reviews(self.decisions, self.reviews)
        self.by_id = {row["id"]: row for row in self.decisions}

    def test_high_confidence_mistake_is_auto_accepted(self):
        row = self.by_id["n5"]
        self.assertEqual(row["route"], "auto")
        self.assertEqual(row["predicted_label"], "bike_issue")
        self.assertEqual(row["reference"], "billing")
        self.assertEqual(row["final_label"], "bike_issue")

    def test_low_confidence_notes_are_queued_and_then_reviewed(self):
        for note_id in ("n3", "n4", "n8"):
            row = self.by_id[note_id]
            self.assertEqual(row["route"], "review")
            self.assertLess(row["confidence"], annotate.DEFAULT_THRESHOLD)
            self.assertEqual(row["final_label"], "other")
            self.assertEqual(row["reason"], "reviewed")

    def test_review_does_not_overwrite_an_auto_label(self):
        poisoned = list(self.reviews) + [{"id": "n1", "label": "billing"}]
        decisions = annotate.annotate(self.records, annotate.DeterministicFallback())
        annotate.apply_reviews(decisions, poisoned)
        saved = {row["id"]: row for row in decisions}["n1"]
        self.assertEqual(saved["route"], "auto")
        self.assertEqual(saved["final_label"], "bike_issue")

    def test_prompt_has_no_reference_label(self):
        client = annotate.ScriptedClient(
            {row["text"]: {"label": "other", "confidence": 0.2} for row in self.records}
        )
        annotate.annotate(self.records, client)
        self.assertEqual(len(client.calls), len(self.records))
        for record, (text, prompt) in zip(self.records, client.calls):
            self.assertEqual(text, record["text"])
            self.assertNotIn("reference", prompt.lower())
            self.assertIn("bike_issue", prompt)
            self.assertIn(record["text"], prompt)

    def test_invalid_output_is_queued(self):
        client = annotate.ScriptedClient(
            {"The brake lever is loose": {"label": "spam", "confidence": 0.99}}
        )
        decisions = annotate.annotate([self.records[0]], client)
        self.assertEqual(decisions[0]["route"], "review")
        self.assertEqual(decisions[0]["reason"], "invalid-output")
        self.assertIsNone(decisions[0]["final_label"])

    def test_scorecard_catches_the_planted_mistake(self):
        metrics = annotate.score(self.decisions)
        self.assertEqual(metrics["n_scored"], 8)
        self.assertEqual(metrics["n_unresolved"], 0)
        self.assertEqual(metrics["n_correct"], 7)
        self.assertAlmostEqual(metrics["accuracy"], 7 / 8)
        self.assertLess(metrics["kappa"], 1)
        bike = metrics["per_class"]["bike_issue"]
        self.assertEqual(bike["fp"], 1)
        self.assertEqual(bike["fn"], 0)
        billing = metrics["per_class"]["billing"]
        self.assertEqual(billing["fn"], 1)
        self.assertAlmostEqual(billing["recall"], 2 / 3)

    def test_unresolved_rows_leave_the_denominator(self):
        decisions = annotate.annotate(self.records, annotate.DeterministicFallback())
        metrics = annotate.score(decisions)
        self.assertEqual(metrics["n_scored"], 5)
        self.assertEqual(sorted(metrics["unresolved_ids"]), ["n3", "n4", "n8"])

    def test_kappa_hand_example(self):
        kappa = annotate.cohen_kappa(["A", "A", "B", "B"], ["A", "B", "B", "B"])
        self.assertAlmostEqual(kappa, 0.5)

    def test_disputed_second_review_is_not_stored(self):
        decisions = annotate.annotate(self.records, annotate.DeterministicFallback())
        disputed = annotate.apply_reviews(
            decisions, self.reviews, load("reviews_b.jsonl")
        )
        self.assertEqual(disputed, ["n4"])
        saved = {row["id"]: row for row in decisions}
        self.assertIsNone(saved["n4"]["final_label"])
        self.assertEqual(saved["n4"]["reason"], "disputed")
        self.assertNotEqual(saved["n4"]["final_label"], saved["n4"]["predicted_label"])
        self.assertEqual(saved["n3"]["final_label"], "other")
        metrics = annotate.score(decisions)
        self.assertNotIn("n4", [row["id"] for row in decisions if row["final_label"]])
        self.assertEqual(metrics["n_unresolved"], 1)
        self.assertIn("n4", metrics["unresolved_ids"])
        self.assertEqual(metrics["n_scored"], 7)

    def test_cli_writes_a_report_without_a_key(self):
        out = ROOT / "out" / "test-report.json"
        if out.exists():
            out.unlink()
        code = annotate.main(
            [
                "--records",
                str(ROOT / "data" / "records.jsonl"),
                "--reviews",
                str(ROOT / "data" / "reviews.jsonl"),
                "--out",
                str(out),
            ]
        )
        self.assertEqual(code, 0)
        report = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(report["client"], "DeterministicFallback")
        self.assertIn("n5", [row["id"] for row in report["decisions"] if row["route"] == "auto"])
        self.assertAlmostEqual(report["metrics"]["accuracy"], 7 / 8)


if __name__ == "__main__":
    unittest.main()
