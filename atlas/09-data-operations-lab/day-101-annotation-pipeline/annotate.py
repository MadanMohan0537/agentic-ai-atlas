"""Label support notes, queue uncertain rows, and score them against a reference set.

The default client is a deterministic phrase matcher. It does not call a network.
A replacement client must implement classify(text, prompt) -> {label, confidence}.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

LABELS = ("bike_issue", "billing", "other")
DEFAULT_THRESHOLD = 0.75

# Highest confidence wins when more than one phrase matches.
PHRASES = (
    ("brake", "bike_issue", 0.93),
    ("flat tire", "bike_issue", 0.92),
    ("chain", "bike_issue", 0.91),
    ("refund", "billing", 0.90),
    ("charged", "billing", 0.90),
    ("invoice", "billing", 0.89),
    ("hours", "other", 0.46),
    ("hello", "other", 0.44),
)


def build_prompt(text: str) -> str:
    return (
        "You label one Harbor Loop support note.\n"
        "Allowed labels: bike_issue, billing, other.\n"
        "If the note names neither a bike fault nor a charge, "
        "use a confidence below 0.75.\n"
        f"Note:\n{text}\n"
    )


class DeterministicFallback:
    """Phrase matcher used when no model endpoint is configured."""

    def classify(self, text: str, prompt: str) -> dict:
        del prompt  # the contract accepts it; the fallback does not parse it
        lowered = text.lower()
        best: tuple[str, float, str] | None = None
        for phrase, label, confidence in PHRASES:
            if phrase in lowered and (best is None or confidence > best[1]):
                best = (label, confidence, phrase)
        if best is None:
            return {"label": "other", "confidence": 0.35, "matched": None}
        return {"label": best[0], "confidence": best[1], "matched": best[2]}


class ScriptedClient:
    """Test double. mapping sends note text to a raw client payload."""

    def __init__(self, mapping: dict[str, dict]):
        self.mapping = mapping
        self.calls: list[tuple[str, str]] = []

    def classify(self, text: str, prompt: str) -> dict:
        self.calls.append((text, prompt))
        return dict(self.mapping[text])


def _valid(label: object, confidence: object) -> bool:
    if label not in LABELS:
        return False
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
        return False
    return 0 <= float(confidence) <= 1


def annotate(records: list[dict], client, threshold: float = DEFAULT_THRESHOLD) -> list[dict]:
    decisions = []
    for record in records:
        prompt = build_prompt(record["text"])
        raw = client.classify(record["text"], prompt)
        label = raw.get("label")
        confidence = raw.get("confidence")
        decision = {
            "id": record["id"],
            "text": record["text"],
            "reference": record.get("reference"),
            "prompt": prompt,
            "predicted_label": None,
            "confidence": None,
            "route": "review",
            "reason": "invalid-output",
            "final_label": None,
        }
        if _valid(label, confidence):
            confidence = float(confidence)
            auto = confidence >= threshold
            decision.update(
                {
                    "predicted_label": label,
                    "confidence": confidence,
                    "route": "auto" if auto else "review",
                    "reason": None if auto else "low-confidence",
                    "final_label": label if auto else None,
                }
            )
        decisions.append(decision)
    return decisions


def _review_map(rows: list[dict] | None) -> dict[str, str]:
    if not rows:
        return {}
    return {row["id"]: row["label"] for row in rows}


def apply_reviews(
    decisions: list[dict],
    reviews: list[dict],
    second: list[dict] | None = None,
) -> list[str]:
    """Store human labels for queued rows only. Return disputed ids.

    A review never overwrites an auto-accepted label. With a second file,
    disagreement leaves the row unresolved instead of keeping the model guess.
    """
    first = _review_map(reviews)
    other = _review_map(second) if second is not None else None
    disputed: list[str] = []
    for decision in decisions:
        if decision["route"] != "review":
            continue
        if other is None:
            label = first.get(decision["id"])
            if label in LABELS:
                decision["final_label"] = label
                decision["reason"] = "reviewed"
            continue
        left = first.get(decision["id"])
        right = other.get(decision["id"])
        if left in LABELS and left == right:
            decision["final_label"] = left
            decision["reason"] = "reviewed"
            continue
        decision["final_label"] = None
        if left is not None and right is not None and left != right:
            decision["reason"] = "disputed"
            disputed.append(decision["id"])
        else:
            decision["reason"] = "unresolved"
    return disputed


def cohen_kappa(reference: list[str], predicted: list[str]) -> float | None:
    count = len(reference)
    if count == 0:
        return None
    if len(predicted) != count:
        raise ValueError("reference and predicted must be the same length")
    observed = sum(gold == guess for gold, guess in zip(reference, predicted)) / count
    labels = sorted(set(reference) | set(predicted))
    chance = 0.0
    for label in labels:
        chance += (reference.count(label) / count) * (predicted.count(label) / count)
    if chance == 1:
        return 1.0
    return (observed - chance) / (1 - chance)


def score(decisions: list[dict]) -> dict:
    scored = [
        row
        for row in decisions
        if row["final_label"] is not None and row["reference"] is not None
    ]
    unresolved = [row["id"] for row in decisions if row["final_label"] is None]
    total = len(scored)
    correct = sum(row["final_label"] == row["reference"] for row in scored)
    accuracy = correct / total if total else None
    per_class = {}
    for label in LABELS:
        true_positive = sum(
            row["final_label"] == label and row["reference"] == label for row in scored
        )
        false_positive = sum(
            row["final_label"] == label and row["reference"] != label for row in scored
        )
        false_negative = sum(
            row["final_label"] != label and row["reference"] == label for row in scored
        )
        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else None
        )
        recall = (
            true_positive / (true_positive + false_negative)
            if true_positive + false_negative
            else None
        )
        per_class[label] = {
            "precision": precision,
            "recall": recall,
            "tp": true_positive,
            "fp": false_positive,
            "fn": false_negative,
        }
    reference = [row["reference"] for row in scored]
    predicted = [row["final_label"] for row in scored]
    return {
        "n_scored": total,
        "n_correct": correct,
        "n_unresolved": len(unresolved),
        "unresolved_ids": unresolved,
        "accuracy": accuracy,
        "raw_agreement": accuracy,
        "kappa": cohen_kappa(reference, predicted),
        "per_class": per_class,
    }


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def build_report(records, client, reviews, second=None, threshold=DEFAULT_THRESHOLD) -> dict:
    decisions = annotate(records, client, threshold)
    disputed = apply_reviews(decisions, reviews, second)
    metrics = score(decisions)
    return {
        "threshold": threshold,
        "client": type(client).__name__,
        "queued_ids": [row["id"] for row in decisions if row["route"] == "review"],
        "disputed_ids": disputed,
        "metrics": metrics,
        "decisions": decisions,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Annotate notes and score a reference set.")
    parser.add_argument("--records", type=Path, required=True)
    parser.add_argument("--reviews", type=Path, required=True)
    parser.add_argument("--reviews-b", type=Path)
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    second = load_jsonl(args.reviews_b) if args.reviews_b else None
    report = build_report(
        load_jsonl(args.records),
        DeterministicFallback(),
        load_jsonl(args.reviews),
        second,
        args.threshold,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
