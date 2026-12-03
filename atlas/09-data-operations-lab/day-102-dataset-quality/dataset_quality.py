"""Evaluate a labeled note file and write a responsible-AI note.

Near duplicates are token Jaccard, not embeddings. Split leakage here means
the same or a near-duplicate text on both sides of a split. Day 10 checks
rider ids. This module does not import it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

REQUIRED_METADATA = ("name", "version", "license", "schema", "known_limits")
TOKEN = re.compile(r"[a-z0-9]+")


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


def normalized(text: str) -> str:
    return " ".join(tokenize(text))


def jaccard(left: list[str], right: list[str]) -> float:
    a = set(left)
    b = set(right)
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)


def _finding(code: str, ids: list[str], detail: str = "") -> dict:
    return {"code": code, "ids": list(ids), "detail": detail}


def _metadata_error(metadata: dict) -> dict | None:
    for key in REQUIRED_METADATA:
        value = metadata.get(key)
        if value in (None, "", []):
            return _finding("metadata-missing", [], key)
    return None


def _pair_allowed(left: list[str], right: list[str], block_tokens: bool) -> bool:
    if not block_tokens:
        return True
    long_left = {token for token in left if len(token) >= 4}
    long_right = {token for token in right if len(token) >= 4}
    return bool(long_left & long_right)


def render_responsible_report(metadata: dict, findings: list[dict]) -> str:
    lines = [
        f"# Responsible-AI note: {metadata.get('name', 'unnamed dataset')}",
        "",
        f"Version: {metadata.get('version', 'unknown')}",
        "",
        "This file has no demographic attributes and is not a fairness audit.",
        "Text that is duplicated across train and test is leakage of notes, not a shared rider id.",
        "",
        "Known limits:",
    ]
    limits = metadata.get("known_limits") or []
    if limits:
        lines.extend(f"- {item}" for item in limits)
    else:
        lines.append("- None recorded.")
    lines.extend(["", "Findings:"])
    if not findings:
        lines.append("- None.")
    else:
        for finding in findings:
            joined = ", ".join(finding["ids"]) if finding["ids"] else finding["detail"]
            lines.append(f"- {finding['code']}: {joined}")
    lines.append("")
    return "\n".join(lines)


def evaluate_dataset(
    records: list[dict],
    metadata: dict,
    source_bytes: bytes | None = None,
    block_tokens: bool = False,
) -> dict:
    missing = _metadata_error(metadata)
    if missing is not None:
        return {
            "status": "fail",
            "findings": [missing],
            "pairs_skipped_by_block": 0,
            "responsible_ai_markdown": render_responsible_report(metadata, [missing]),
        }

    findings: list[dict] = []
    if source_bytes is not None and metadata.get("content_sha256"):
        digest = hashlib.sha256(source_bytes).hexdigest()
        if digest != metadata["content_sha256"]:
            findings.append(_finding("metadata-stale", [], "content hash does not match metadata"))

    threshold = float(metadata.get("near_jaccard", 0.8))
    minimum = int(metadata.get("min_per_class", 1))
    declared = list(metadata.get("labels") or [])

    usable = []
    for record in records:
        text = record.get("text")
        label = record.get("label")
        if "label" not in record or label in (None, ""):
            findings.append(_finding("incomplete", [record.get("id", "")], "missing-label"))
            continue
        if text is None or normalized(str(text)) == "":
            findings.append(_finding("incomplete", [record["id"]], "empty-text"))
            continue
        if declared and label not in declared:
            findings.append(_finding("unknown-label", [record["id"]], str(label)))
        usable.append(record)

    counts: dict[str, int] = {label: 0 for label in declared}
    for record in usable:
        counts[record["label"]] = counts.get(record["label"], 0) + 1
    for label, count in counts.items():
        if count < minimum:
            findings.append(
                _finding("under-represented", [label], f"count {count} < min {minimum}")
            )

    tokens = {record["id"]: tokenize(record["text"]) for record in usable}
    norms = {record["id"]: normalized(record["text"]) for record in usable}
    labels = {record["id"]: record["label"] for record in usable}
    splits = {record["id"]: record.get("split") for record in usable}
    skipped = 0
    ids = [record["id"] for record in usable]
    for index, left in enumerate(ids):
        for right in ids[index + 1 :]:
            exact = norms[left] == norms[right]
            if exact:
                findings.append(_finding("exact-duplicate", sorted((left, right))))
                if labels[left] != labels[right]:
                    findings.append(_finding("label-conflict", sorted((left, right)), "exact"))
                if splits[left] != splits[right]:
                    findings.append(_finding("split-leakage", sorted((left, right)), "exact"))
                continue
            if not _pair_allowed(tokens[left], tokens[right], block_tokens):
                skipped += 1
                continue
            score = jaccard(tokens[left], tokens[right])
            if score < threshold:
                continue
            pair = sorted((left, right))
            findings.append(
                _finding("near-duplicate", pair, f"jaccard {score:.3f}")
            )
            if labels[left] != labels[right]:
                findings.append(_finding("label-conflict", pair, "near"))
            if splits[left] != splits[right]:
                findings.append(_finding("split-leakage", pair, "near"))

    status = "fail" if findings else "pass"
    return {
        "status": status,
        "findings": findings,
        "class_counts": counts,
        "pairs_skipped_by_block": skipped,
        "responsible_ai_markdown": render_responsible_report(metadata, findings),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate a training note file.")
    parser.add_argument("--notes", type=Path, required=True)
    parser.add_argument("--metadata", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--block",
        action="store_true",
        help="Only compare near-duplicate pairs that share a token of length 4 or more.",
    )
    args = parser.parse_args(argv)
    metadata = json.loads(args.metadata.read_text(encoding="utf-8"))
    source = args.notes.read_bytes()
    result = evaluate_dataset(load_jsonl(args.notes), metadata, source, block_tokens=args.block)
    args.out.mkdir(parents=True, exist_ok=True)
    payload = {key: value for key, value in result.items() if key != "responsible_ai_markdown"}
    (args.out / "quality.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (args.out / "responsible_ai.md").write_text(
        result["responsible_ai_markdown"], encoding="utf-8"
    )
    return 1 if result["findings"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
