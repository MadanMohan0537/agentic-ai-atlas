import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import dataset_quality as dq  # noqa: E402


def codes(result: dict) -> set[str]:
    return {finding["code"] for finding in result["findings"]}


def has_pair(result: dict, code: str, left: str, right: str) -> bool:
    wanted = {left, right}
    return any(
        finding["code"] == code and set(finding["ids"]) == wanted
        for finding in result["findings"]
    )


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.notes_path = ROOT / "data" / "notes.jsonl"
        self.meta_path = ROOT / "data" / "metadata.json"
        self.records = dq.load_jsonl(self.notes_path)
        self.metadata = json.loads(self.meta_path.read_text(encoding="utf-8"))
        self.source = self.notes_path.read_bytes()
        self.result = dq.evaluate_dataset(self.records, self.metadata, self.source)

    def test_sample_plants_each_failure(self):
        found = codes(self.result)
        self.assertIn("incomplete", found)
        self.assertIn("exact-duplicate", found)
        self.assertIn("near-duplicate", found)
        self.assertIn("label-conflict", found)
        self.assertIn("split-leakage", found)
        self.assertIn("under-represented", found)
        self.assertTrue(has_pair(self.result, "exact-duplicate", "r1", "r2"))
        self.assertTrue(has_pair(self.result, "near-duplicate", "r1", "r3"))
        self.assertTrue(has_pair(self.result, "label-conflict", "r1", "r3"))
        self.assertTrue(has_pair(self.result, "split-leakage", "r1", "r3"))
        self.assertFalse(has_pair(self.result, "near-duplicate", "r1", "r2"))
        self.assertFalse(has_pair(self.result, "split-leakage", "r1", "r2"))
        incomplete = {
            (tuple(finding["ids"]), finding["detail"])
            for finding in self.result["findings"]
            if finding["code"] == "incomplete"
        }
        self.assertIn((("r5",), "empty-text"), incomplete)
        self.assertIn((("r7",), "missing-label"), incomplete)
        under = [
            finding
            for finding in self.result["findings"]
            if finding["code"] == "under-represented"
        ]
        self.assertEqual(under[0]["ids"], ["other"])

    def test_clean_fixture_has_no_findings(self):
        records = [
            {"id": "a", "text": "alpha brake note", "label": "bike_issue", "split": "train"},
            {"id": "b", "text": "beta invoice note", "label": "billing", "split": "train"},
            {"id": "c", "text": "gamma chain note", "label": "bike_issue", "split": "train"},
            {"id": "d", "text": "delta payment note", "label": "billing", "split": "train"},
        ]
        metadata = {
            "name": "clean",
            "version": "1",
            "license": "CC0-1.0",
            "schema": ["id", "text", "label", "split"],
            "known_limits": ["toy"],
            "min_per_class": 2,
            "labels": ["bike_issue", "billing"],
        }
        result = dq.evaluate_dataset(records, metadata)
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["findings"], [])

    def test_missing_license_stops_before_pairing(self):
        metadata = dict(self.metadata)
        metadata.pop("license")
        result = dq.evaluate_dataset(self.records, metadata, self.source)
        self.assertEqual(codes(result), {"metadata-missing"})
        self.assertEqual(result["findings"][0]["detail"], "license")

    def test_responsible_note_declines_a_fairness_audit(self):
        note = self.result["responsible_ai_markdown"]
        self.assertIn(f"Version: {self.metadata['version']}", note)
        self.assertIn("not a fairness audit", note)
        self.assertIn("not a shared rider id", note)

    def test_stale_hash_is_a_finding(self):
        result = dq.evaluate_dataset(self.records, self.metadata, b"edited")
        self.assertIn("metadata-stale", codes(result))

    def test_block_keeps_the_brake_pair_and_skips_unrelated_short_notes(self):
        blocked = dq.evaluate_dataset(
            self.records, self.metadata, self.source, block_tokens=True
        )
        self.assertTrue(has_pair(blocked, "near-duplicate", "r1", "r3"))
        short = [
            {"id": "s1", "text": "hi", "label": "other", "split": "train"},
            {"id": "s2", "text": "yo", "label": "other", "split": "train"},
        ]
        metadata = {
            "name": "short",
            "version": "1",
            "license": "CC0-1.0",
            "schema": ["id", "text", "label", "split"],
            "known_limits": ["toy"],
            "min_per_class": 1,
            "labels": ["other"],
        }
        result = dq.evaluate_dataset(short, metadata, block_tokens=True)
        self.assertGreaterEqual(result["pairs_skipped_by_block"], 1)
        self.assertNotIn("near-duplicate", codes(result))

    def test_jaccard_of_the_planted_near_pair(self):
        left = dq.tokenize("brake lever loose at dock 4")
        right = dq.tokenize("brake lever is loose at dock 4")
        self.assertGreaterEqual(dq.jaccard(left, right), 0.8)

    def test_cli_writes_report_and_exits_nonzero_on_findings(self):
        out = ROOT / "out" / "cli"
        code = dq.main(
            ["--notes", str(self.notes_path), "--metadata", str(self.meta_path), "--out", str(out)]
        )
        self.assertEqual(code, 1)
        report = json.loads((out / "quality.json").read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "fail")
        note = (out / "responsible_ai.md").read_text(encoding="utf-8")
        self.assertIn("0.1.0", note)


if __name__ == "__main__":
    unittest.main()
