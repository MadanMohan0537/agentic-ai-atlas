# AI-Powered Data Annotation Pipeline

**Day 101** · **Advanced** · Phase 09: Data Operations Lab

Classify support notes with a pluggable model, queue low-confidence rows, and score them against a reference set.

## Concept

Harbor Loop wants a label on every support note: bike_issue, billing, or other. Day 08 already measured whether two people could apply that guideline, and it stopped before any model. This bonus project is the operational step after that, not a second copy of it. A pluggable client reads the note and returns a label plus a confidence. Rows at or above a threshold are accepted. Rows below it land on a review queue with the note id, the proposed label, and the confidence, and a person supplies the label that will be stored. Phase 06 is where agent behavior is scored with harnesses. This day scores labels against a reference set. It does not train a classifier, which is Day 94, and it does not price reviewer capacity or a review SLA. The reference implementation runs with a deterministic keyword client so the queue and the metrics are reproducible without a key. You can swap in another client that speaks the same two-argument contract.

## Approach

Build the prompt in one function: the allowed labels, an instruction to lower confidence when the note names neither a bike fault nor a charge, and the note text. The prompt must not contain the reference label. The pipeline passes only the text and that prompt to the client. If the client returns an unknown label or a confidence outside 0 to 1, the row is not auto-accepted. It is queued with an invalid-output reason. The deterministic fallback matches a short, ordered list of phrases and keeps the highest confidence when two phrases hit. A threshold of 0.75 is the default and lives in one constant. Human reviews are a JSONL file of id and label. They apply only to queued rows. A review cannot silently overwrite an auto-accepted label. Scoring uses the final label: the model label on auto rows, the human label on reviewed rows. Unresolved queued rows stay out of the denominator and are counted on their own line.

## Components

| Piece | Role |
| --- | --- |
| Prompt builder | Labels, the uncertainty instruction, and the note text. No reference label. |
| Model client | classify(text, prompt) returns a label and a confidence. Deterministic fallback included. |
| Router | Auto-accept at or above the threshold. Otherwise write a queue row. |
| Review file | Human labels applied only to queued ids. |
| Scorecard | Accuracy, per-class precision and recall, raw agreement, and Cohen's kappa against the reference. |

## How it works

1. Load the synthetic notes. Each row has an id, a text, and a reference label the client never sees.
2. Build the prompt and call the client. Record the prompt on the decision so a test can show the reference label was not inside it.
3. Route on confidence. Invalid client output is a queue row, not an accepted label.
4. Apply the review file to queued ids only. Leave auto-accepted labels unchanged.
5. Score final labels against the reference. Report unresolved ids separately from the accuracy denominator.
6. Write `out/report.json` with routes, metrics, and the list of queued ids.

## Evaluation

The shipped notes plant one high-confidence mistake: a refund caused by a brake failure. The fallback prefers the brake phrase, auto-accepts bike_issue, and the reference label is billing. That row must lower accuracy. It must not be hidden by the queue. Three vague notes fall below 0.75 and are queued. After the review file fills them, the scorecard reports accuracy, precision and recall for each of the three labels, raw agreement, and kappa. A separate four-row hand example locks kappa at 0.5 so the formula is not only fitted to this file. Queued rows with no review stay out of the denominator. Day 08's kappa was between two people. Here one side of the comparison is the final stored label and the other is the reference set.

## Tech stack

- Python 3.11 or newer
- Standard library only: json, argparse, unittest
- Deterministic fallback client. No network and no API key

## Setup

1. From `atlas/09-data-operations-lab/day-101-annotation-pipeline/`, create a virtual environment only if you want one. No packages are required.
2. Run `python3 -m unittest discover -s tests -v`.
3. Run `python3 annotate.py --records data/records.jsonl --reviews data/reviews.jsonl --out out/report.json`.
4. Read `out/report.json`. The brake-and-refund note is auto-accepted and wrong. The hours note is queued.
5. Optional: pass `--client scripted` only in tests. The default command uses the deterministic fallback.

## What done looks like

- The default command finishes with no API key and writes a report.
- The brake-and-refund note is auto-accepted with the wrong label, and accuracy is below 1.
- Notes under the threshold are queued, and a review does not overwrite an auto-accepted row.
- An unknown label or an out-of-range confidence is queued as invalid output.
- The prompt stored on a decision does not contain the reference label.
- Kappa on the hand example is 0.5, and the note file's kappa is reported beside accuracy.

## Step ahead

A single reviewer can be wrong, and Day 08 already showed that two people disagree. The follow-on is a second review file on the same queued ids. When the two labels differ, the row becomes disputed: it is not stored, it stays out of the accuracy denominator, and it is listed in `disputed`. When they agree, the agreed label is stored. A disputed row must not fall back to the model's low-confidence guess. The reference program implements this as `apply_reviews` with a second file. It is a harder queue rule, not a staffing model and not a calibration study.
