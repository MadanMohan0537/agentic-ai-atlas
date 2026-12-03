# AI Training Dataset Quality Framework

**Day 102** · **Advanced** · Phase 09: Data Operations Lab

Check a training set for gaps, exact and near duplicates, label conflicts, class mix, and split leakage, then write a responsible-AI note.

## Concept

A training file can look tidy and still be unfit to learn from. This project evaluates a small labeled note file and writes one report. It checks completeness, exact duplicates, near duplicates, label consistency, class representativeness, and train/test leakage. Several earlier days already taught a piece of this. Day 01 refuses bad rental rows. Day 05 profiles exact duplicate notes. Day 10 finds the same rider on both sides of a split. This day does not rebuild those exercises. It runs the dataset-level versions and names the earlier day in the report when the idea rhymes: leakage here is near-duplicate text across splits, not a shared rider id. Nothing is trained. Day 94 fits a small model. This day asks whether the table should be fit at all. The responsible-AI note says what was measured and what was not. There are no demographic fields, so the report is not a fairness audit and must not read like one.

## Approach

Required fields are id, text, label, and split. Empty text and a missing label are incompleteness findings, and those rows do not enter class counts. Exact duplicates use the normalized text. Near duplicates use token Jaccard at a threshold stored in metadata, default 0.8, and exact pairs are not also reported as near pairs. A label conflict is an exact or near pair whose labels differ. Representativeness uses `min_per_class` from metadata. Leakage is an exact or near pair whose splits differ. Same-split duplicates are quality problems and are not called leakage. Metadata must name the dataset, a version, a license, the schema, and known limits. The report's status is fail when any finding exists. The command still writes the report. Findings are the result, not a crash. A clean fixture with a complete, single-split, balanced file must produce an empty finding list so the checks can pass.

## Components

| Piece | Role |
| --- | --- |
| Completeness check | Required fields and non-empty text. Incomplete rows stay out of class counts. |
| Duplicate checks | Exact normalized text, and token-Jaccard near pairs above the metadata threshold. |
| Label and mix checks | Conflicts on duplicate pairs, and classes below the minimum count. |
| Leakage check | Exact or near pairs that cross the train and test split. Cross-references Day 10, which keys on rider id. |
| Metadata and responsible-AI note | Version, license, schema, known limits, and an explicit non-claim about fairness. |

## How it works

1. Load JSONL notes and `metadata.json`. Refuse to score if a required metadata key is absent.
2. Flag incomplete rows, then drop them from class counts and from duplicate pairing only when the text is empty.
3. Find exact pairs, then near pairs among the remaining texts.
4. From those pairs, flag label conflicts and cross-split leakage separately.
5. Compare class counts with `min_per_class` and flag any class below it.
6. Write `out/quality.json` and `out/responsible_ai.md`. The markdown states the version, the finding codes, and the limits.

## Evaluation

The shipped file plants each failure on purpose: a missing label, an empty text, an exact duplicate, a near duplicate with a different label and a different split, and a class with a single row. Tests assert those finding codes and the ids on them. A second, in-memory fixture with two labels, two rows each, unique texts, and one split must return no findings. The responsible-AI note must include the dataset version and the sentence that this is not a fairness audit. Day 10's overlap test is a different fixture. Do not import it. If someone later confuses rider leakage with text leakage, the report wording is what keeps them apart.

## Tech stack

- Python 3.11 or newer
- Standard library `hashlib`, `json`, `re`, and `unittest`
- No embedding model and no network call for near-duplicate detection

## Setup

1. From `atlas/09-data-operations-lab/day-102-dataset-quality/`, run `python3 -m unittest discover -s tests -v`.
2. Run `python3 dataset_quality.py --notes data/notes.jsonl --metadata data/metadata.json --out out`.
3. Open `out/quality.json` and confirm the planted finding codes are present.
4. Open `out/responsible_ai.md` and confirm it names the version and declines a fairness claim.
5. The command exits 1 when findings exist, after the files are written. A clean fixture, used in tests, exits 0.

## What done looks like

- The sample report contains incomplete rows, an exact duplicate, a near duplicate, a label conflict, cross-split leakage, and an under-represented class.
- Exact pairs are not double-counted as near pairs.
- Same-split duplicates are not labeled as leakage.
- The clean fixture produces no findings.
- The responsible-AI note names the version and states that the file has no demographic attributes and is not a fairness audit.
- Required metadata keys are enforced. A missing license fails the run before pairing starts.

## Step ahead

The full pair loop is honest and quadratic. The follow-on blocks comparisons: only pairs that share a token of at least four characters are scored for near-duplicates. The planted brake-lever pair still shares long tokens and must still be found. Two short notes that share no long token must not be compared, and the report records how many pairs the block skipped. A second follow-on pins `content_sha256` in metadata to the file bytes. A one-character edit with an unchanged hash is a `metadata-stale` finding. That is metadata management, not a new model card product. Day 76's immutable eval ids stay where they are.
