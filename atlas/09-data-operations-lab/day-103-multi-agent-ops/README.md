# Multi-Agent Data Operations Automation

**Day 103** · **Advanced** · Phase 09: Data Operations Lab

Run intake, classification, validation, exceptions, and reporting as separate stages, each with a narrow context packet.

## Concept

Day 101 can label a note and Day 102 can say the table is unfit. An operations workflow has to run those jobs in order, keep their failures, and write one report a person can read. This project splits that work into five stages: intake, classification, validation, exception handling, and operational reporting. Each stage is a function with its own instruction string. The orchestrator does not hand a stage the previous stage's instruction or the full raw history. It hands a context packet: batch id, the rows that stage is allowed to see, and the summary counts it needs. Day 56 passed a handoff file between two roles. Day 57 drew a state table. Day 82 made a mart safe to rerun. This day uses a fixed stage order, overwrites the batch report instead of appending, and calls the Day 101 and Day 102 programs as libraries. It does not reimplement Jaccard or kappa.

## Approach

Intake drops rows that lack an id or a non-empty text and records them as rejections. Classification calls Day 101's router with the deterministic client and the same 0.75 threshold. It never receives the reference label, and it does not receive quality findings, because those do not exist yet. Validation builds a frame of accepted rows with the predicted label and a single split value, then calls Day 102. Exception handling lists intake rejections, review-routed ids, and quality finding codes. It does not delete them and it does not relabel. Reporting writes counts that must add up: input equals intake rejections plus classified rows, and classified equals auto-accepted plus queued. A stage that raises stops the run. Later stages do not run, and the status is failed. Running the same batch twice overwrites `out/<batch_id>.json` and yields the same bytes.

## Components

| Piece | Role |
| --- | --- |
| Intake stage | Required id and text. Rejected rows never reach the classifier. |
| Classification stage | Day 101 router and deterministic client, on a packet with no reference labels. |
| Validation stage | Day 102 checks on accepted rows only. |
| Exception stage | Rejections, review queue ids, and quality findings, kept rather than dropped. |
| Report stage | Counts that add up, written per batch id so a rerun overwrites. |

## How it works

1. Read a batch file of notes. The sample includes an empty text, a vague note, a clean pair, and an exact duplicate.
2. Run intake. Hold rejected rows out of every later packet.
3. Build the classification packet and call Day 101. Record the instruction id for that stage.
4. Build the validation frame from accepted rows and call Day 102. Do not pass rejected ids.
5. Collect exceptions from the three upstream summaries.
6. Write the operational report. If a stage raises, stop and record the failed stage name.

## Evaluation

The sample batch is the test fixture. One row has empty text and must be intake-rejected, absent from the validation id list. One vague note must be queued by Day 101's threshold. Two rows share exact text, so Day 102 must report an exact duplicate and must not be required to report split leakage, because the batch uses one split. Report counts must satisfy input = rejected + classified and classified = auto-accepted + queued. A second run writes identical bytes. A client that raises during classification leaves status failed and does not mark the report stage complete. The classification packet's keys are batch id, records, and threshold. It does not contain the validation instruction or a quality-finding list.

## Tech stack

- Python 3.11 or newer
- Day 101 `annotate.py` and Day 102 `dataset_quality.py`, loaded by path
- Standard library `json`, `importlib`, and `unittest`. No paid API

## Setup

1. From `atlas/09-data-operations-lab/day-103-multi-agent-ops/`, run `python3 -m unittest discover -s tests -v`.
2. Run `python3 orchestrate.py --batch data/batch.jsonl --out out`.
3. Open `out/batch-07.json` and check the counts and the exception ids.
4. Run the command again and confirm the file bytes do not change.
5. Days 101 and 102 must stay importable beside this folder. Do not copy their scoring code into this file.

## What done looks like

- The sample run queues the vague note, rejects the empty text, and reports the exact duplicate.
- Rejected ids are absent from the validation id list.
- Report counts add up, and a second run matches the first byte for byte.
- The classification packet does not include quality findings or the reference label.
- A raising client stops the run at classification and does not complete reporting.
- kappa and Jaccard are computed in Days 101 and 102, not reimplemented here.

## Step ahead

The report stage currently trusts the counts the earlier stages put in their summaries. The follow-on recomputes those counts from the row lists and refuses to write a successful report if the summaries disagree with the lists. Fixture a stubbed classification summary that claims zero queued rows while the row list contains a review route. The run must finish as failed with reason `count-mismatch`, and it must not overwrite a previous good report for that batch id. The control is a checksum between stages, not a new agent and not a second copy of the Day 82 mart.
