"""Five-stage data-ops run. Classification and validation are Days 101 and 102.

This module does not reimplement kappa or Jaccard. It loads those programs
by path and passes each stage a narrow packet.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

INSTRUCTIONS = {
    "intake": "Accept a record only when id and text are present. Do not classify.",
    "classify": "Assign one label and a confidence. Do not decide dataset-quality findings.",
    "validate": "Run the dataset quality checks. Do not relabel rows.",
    "exceptions": "List intake rejects, review routes, and quality findings. Do not drop them.",
    "report": "Summarize counts from the stage summaries. Do not invent a new label.",
}

OPS_METADATA = {
    "name": "ops-batch",
    "version": "0",
    "license": "CC0-1.0",
    "schema": ["id", "text", "label", "split"],
    "known_limits": [
        "Operational batch, not a training release.",
        "Not a fairness audit.",
    ],
    "min_per_class": 1,
    "near_jaccard": 0.8,
    "labels": ["bike_issue", "billing", "other"],
}


def load_module(folder: str, filename: str, module_name: str):
    path = ROOT / folder / filename
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def classification_packet(batch_id: str, records: list[dict], threshold: float) -> dict:
    """The only object the classification stage is allowed to see."""
    visible = []
    for record in records:
        visible.append({"id": record["id"], "text": record["text"]})
    return {"batch_id": batch_id, "records": visible, "threshold": threshold}


def intake(records: list[dict]) -> tuple[list[dict], list[dict]]:
    accepted = []
    rejected = []
    for record in records:
        text = record.get("text")
        if not record.get("id") or text is None or not str(text).strip():
            rejected.append({"id": record.get("id"), "reason": "intake-reject"})
            continue
        accepted.append({"id": record["id"], "text": text})
    return accepted, rejected


def counts_match(decisions: list[dict], claimed_queued: int) -> bool:
    actual = sum(1 for row in decisions if row["route"] == "review")
    return actual == claimed_queued


def run_batch(
    records: list[dict],
    batch_id: str = "batch-07",
    client=None,
    threshold: float = 0.75,
    claimed_queued: int | None = None,
    recount: bool = True,
    out_dir: Path | None = None,
) -> dict:
    annotate = load_module("day-101-annotation-pipeline", "annotate.py", "day101_annotate")
    quality = load_module("day-102-dataset-quality", "dataset_quality.py", "day102_quality")
    if client is None:
        client = annotate.DeterministicFallback()

    stages: list[str] = []
    trace: list[dict] = []
    current = "intake"
    try:
        accepted, rejected = intake(records)
        stages.append("intake")
        trace.append({"stage": "intake", "instruction": INSTRUCTIONS["intake"]})

        current = "classify"
        packet = classification_packet(batch_id, accepted, threshold)
        trace.append(
            {
                "stage": "classify",
                "instruction": INSTRUCTIONS["classify"],
                "packet_keys": sorted(packet),
            }
        )
        prepared = [
            {"id": row["id"], "text": row["text"], "reference": None}
            for row in packet["records"]
        ]
        decisions = annotate.annotate(prepared, client, packet["threshold"])
        stages.append("classify")

        current = "validate"
        frame = []
        for decision in decisions:
            if decision["predicted_label"] is None:
                continue
            frame.append(
                {
                    "id": decision["id"],
                    "text": decision["text"],
                    "label": decision["predicted_label"],
                    "split": "ops",
                }
            )
        quality_result = quality.evaluate_dataset(frame, OPS_METADATA)
        stages.append("validate")
        trace.append({"stage": "validate", "instruction": INSTRUCTIONS["validate"]})
        current = "exceptions"

        queued = [row["id"] for row in decisions if row["route"] == "review"]
        invalid = [row["id"] for row in decisions if row["reason"] == "invalid-output"]
        exceptions = {
            "intake_rejected": [row["id"] for row in rejected],
            "queued_for_review": queued,
            "invalid_output": invalid,
            "quality_findings": quality_result["findings"],
        }
        stages.append("exceptions")
        trace.append({"stage": "exceptions", "instruction": INSTRUCTIONS["exceptions"]})
        current = "report"

        classified = len(decisions)
        auto = sum(1 for row in decisions if row["route"] == "auto")
        summary = {
            "input": len(records),
            "intake_rejected": len(rejected),
            "classified": classified,
            "auto_accepted": auto,
            "queued_for_review": len(queued),
        }
        if summary["input"] != summary["intake_rejected"] + summary["classified"]:
            raise RuntimeError("intake counts do not add up")
        if summary["classified"] != summary["auto_accepted"] + summary["queued_for_review"]:
            raise RuntimeError("route counts do not add up")

        claimed = summary["queued_for_review"] if claimed_queued is None else claimed_queued
        if recount and not counts_match(decisions, claimed):
            return {
                "batch_id": batch_id,
                "status": "failed",
                "reason": "count-mismatch",
                "stages": stages,
                "trace": trace,
                "wrote": False,
            }

        report = {
            "batch_id": batch_id,
            "status": "completed",
            "counts": summary,
            "exceptions": exceptions,
            "validated_ids": [row["id"] for row in frame],
            "stages": stages + ["report"],
            "trace": trace + [{"stage": "report", "instruction": INSTRUCTIONS["report"]}],
        }
        wrote = False
        if out_dir is not None:
            out_dir.mkdir(parents=True, exist_ok=True)
            path = out_dir / f"{batch_id}.json"
            path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            wrote = True
        report["wrote"] = wrote
        return report
    except Exception as exc:  # a stage failure stops the run
        return {
            "batch_id": batch_id,
            "status": "failed",
            "failed_stage": current,
            "error": str(exc),
            "stages": stages,
            "trace": trace,
            "wrote": False,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the five-stage data-ops workflow.")
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--batch-id", default="batch-07")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-recount", action="store_true")
    args = parser.parse_args(argv)
    report = run_batch(
        load_jsonl(args.batch),
        batch_id=args.batch_id,
        recount=not args.no_recount,
        out_dir=args.out,
    )
    return 0 if report["status"] == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
