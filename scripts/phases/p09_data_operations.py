"""Phase 9 — Data Operations Lab. Bonus days 101–103."""

PHASE = {
    "id": "09",
    "dir": "09-data-operations-lab",
    "name": "Data Operations Lab",
    "blurb": "Bonus projects. Days 101–103 do not renumber the core plan. They ship a runnable annotation pipeline, a dataset-quality report, and a five-stage ops workflow on synthetic notes, with a deterministic model client and no paid API.",
    "outcome": "Run annotation, dataset checks, and a staged ops workflow offline, and point at the earlier day each check came from.",
    "goal": "Finish the bonus section with three programs that run on synthetic notes: a classifier that queues uncertain rows for a person, a quality report that names gaps and leakage without training a model, and an orchestrator that hands each stage only the context that stage is allowed to see.",
    "skills": [
        "Annotation with a pluggable model client",
        "Confidence thresholds and a human review queue",
        "Accuracy, per-class precision and recall, and agreement",
        "Dataset completeness, duplicates, and label consistency",
        "Representativeness and train/test leakage checks",
        "Dataset metadata and a responsible-AI report",
        "Multi-stage orchestration and context packets",
        "Quality controls that stop a run when a stage fails",
    ],
    "projects": [
        {
            "day": 101,
            "slug": "annotation-pipeline",
            "title": "AI-Powered Data Annotation Pipeline",
            "level": "Advanced",
            "summary": "Classify support notes with a pluggable model, queue low-confidence rows, and score them against a reference set.",
            "concept": """
Harbor Loop wants a label on every support note: bike_issue, billing, or other. Day 08 already measured whether two people could apply that guideline, and it stopped before any model. This bonus project is the operational step after that, not a second copy of it. A pluggable client reads the note and returns a label plus a confidence. Rows at or above a threshold are accepted. Rows below it land on a review queue with the note id, the proposed label, and the confidence, and a person supplies the label that will be stored. Phase 06 is where agent behavior is scored with harnesses. This day scores labels against a reference set. It does not train a classifier, which is Day 94, and it does not price reviewer capacity or a review SLA. The reference implementation runs with a deterministic keyword client so the queue and the metrics are reproducible without a key. You can swap in another client that speaks the same two-argument contract.
            """.strip(),
            "approach": """
Build the prompt in one function: the allowed labels, an instruction to lower confidence when the note names neither a bike fault nor a charge, and the note text. The prompt must not contain the reference label. The pipeline passes only the text and that prompt to the client. If the client returns an unknown label or a confidence outside 0 to 1, the row is not auto-accepted. It is queued with an invalid-output reason. The deterministic fallback matches a short, ordered list of phrases and keeps the highest confidence when two phrases hit. A threshold of 0.75 is the default and lives in one constant. Human reviews are a JSONL file of id and label. They apply only to queued rows. A review cannot silently overwrite an auto-accepted label. Scoring uses the final label: the model label on auto rows, the human label on reviewed rows. Unresolved queued rows stay out of the denominator and are counted on their own line.
            """.strip(),
            "components": [
                ("Prompt builder", "Labels, the uncertainty instruction, and the note text. No reference label."),
                ("Model client", "classify(text, prompt) returns a label and a confidence. Deterministic fallback included."),
                ("Router", "Auto-accept at or above the threshold. Otherwise write a queue row."),
                ("Review file", "Human labels applied only to queued ids."),
                ("Scorecard", "Accuracy, per-class precision and recall, raw agreement, and Cohen's kappa against the reference."),
            ],
            "flow": [
                "Load the synthetic notes. Each row has an id, a text, and a reference label the client never sees.",
                "Build the prompt and call the client. Record the prompt on the decision so a test can show the reference label was not inside it.",
                "Route on confidence. Invalid client output is a queue row, not an accepted label.",
                "Apply the review file to queued ids only. Leave auto-accepted labels unchanged.",
                "Score final labels against the reference. Report unresolved ids separately from the accuracy denominator.",
                "Write `out/report.json` with routes, metrics, and the list of queued ids.",
            ],
            "evaluation": """
The shipped notes plant one high-confidence mistake: a refund caused by a brake failure. The fallback prefers the brake phrase, auto-accepts bike_issue, and the reference label is billing. That row must lower accuracy. It must not be hidden by the queue. Three vague notes fall below 0.75 and are queued. After the review file fills them, the scorecard reports accuracy, precision and recall for each of the three labels, raw agreement, and kappa. A separate four-row hand example locks kappa at 0.5 so the formula is not only fitted to this file. Queued rows with no review stay out of the denominator. Day 08's kappa was between two people. Here one side of the comparison is the final stored label and the other is the reference set.
            """.strip(),
            "stack": [
                "Python 3.11 or newer",
                "Standard library only: json, argparse, unittest",
                "Deterministic fallback client. No network and no API key",
            ],
            "setup": [
                "From `atlas/09-data-operations-lab/day-101-annotation-pipeline/`, create a virtual environment only if you want one. No packages are required.",
                "Run `python3 -m unittest discover -s tests -v`.",
                "Run `python3 annotate.py --records data/records.jsonl --reviews data/reviews.jsonl --out out/report.json`.",
                "Read `out/report.json`. The brake-and-refund note is auto-accepted and wrong. The hours note is queued.",
                "Optional: pass `--client scripted` only in tests. The default command uses the deterministic fallback.",
            ],
            "done": [
                "The default command finishes with no API key and writes a report.",
                "The brake-and-refund note is auto-accepted with the wrong label, and accuracy is below 1.",
                "Notes under the threshold are queued, and a review does not overwrite an auto-accepted row.",
                "An unknown label or an out-of-range confidence is queued as invalid output.",
                "The prompt stored on a decision does not contain the reference label.",
                "Kappa on the hand example is 0.5, and the note file's kappa is reported beside accuracy.",
            ],
            "ahead": """
A single reviewer can be wrong, and Day 08 already showed that two people disagree. The follow-on is a second review file on the same queued ids. When the two labels differ, the row becomes disputed: it is not stored, it stays out of the accuracy denominator, and it is listed in `disputed`. When they agree, the agreed label is stored. A disputed row must not fall back to the model's low-confidence guess. The reference program implements this as `apply_reviews` with a second file. It is a harder queue rule, not a staffing model and not a calibration study.
            """.strip(),
        },
        {
            "day": 102,
            "slug": "dataset-quality",
            "title": "AI Training Dataset Quality Framework",
            "level": "Advanced",
            "summary": "Check a training set for gaps, exact and near duplicates, label conflicts, class mix, and split leakage, then write a responsible-AI note.",
            "concept": """
A training file can look tidy and still be unfit to learn from. This project evaluates a small labeled note file and writes one report. It checks completeness, exact duplicates, near duplicates, label consistency, class representativeness, and train/test leakage. Several earlier days already taught a piece of this. Day 01 refuses bad rental rows. Day 05 profiles exact duplicate notes. Day 10 finds the same rider on both sides of a split. This day does not rebuild those exercises. It runs the dataset-level versions and names the earlier day in the report when the idea rhymes: leakage here is near-duplicate text across splits, not a shared rider id. Nothing is trained. Day 94 fits a small model. This day asks whether the table should be fit at all. The responsible-AI note says what was measured and what was not. There are no demographic fields, so the report is not a fairness audit and must not read like one.
            """.strip(),
            "approach": """
Required fields are id, text, label, and split. Empty text and a missing label are incompleteness findings, and those rows do not enter class counts. Exact duplicates use the normalized text. Near duplicates use token Jaccard at a threshold stored in metadata, default 0.8, and exact pairs are not also reported as near pairs. A label conflict is an exact or near pair whose labels differ. Representativeness uses `min_per_class` from metadata. Leakage is an exact or near pair whose splits differ. Same-split duplicates are quality problems and are not called leakage. Metadata must name the dataset, a version, a license, the schema, and known limits. The report's status is fail when any finding exists. The command still writes the report. Findings are the result, not a crash. A clean fixture with a complete, single-split, balanced file must produce an empty finding list so the checks can pass.
            """.strip(),
            "components": [
                ("Completeness check", "Required fields and non-empty text. Incomplete rows stay out of class counts."),
                ("Duplicate checks", "Exact normalized text, and token-Jaccard near pairs above the metadata threshold."),
                ("Label and mix checks", "Conflicts on duplicate pairs, and classes below the minimum count."),
                ("Leakage check", "Exact or near pairs that cross the train and test split. Cross-references Day 10, which keys on rider id."),
                ("Metadata and responsible-AI note", "Version, license, schema, known limits, and an explicit non-claim about fairness."),
            ],
            "flow": [
                "Load JSONL notes and `metadata.json`. Refuse to score if a required metadata key is absent.",
                "Flag incomplete rows, then drop them from class counts and from duplicate pairing only when the text is empty.",
                "Find exact pairs, then near pairs among the remaining texts.",
                "From those pairs, flag label conflicts and cross-split leakage separately.",
                "Compare class counts with `min_per_class` and flag any class below it.",
                "Write `out/quality.json` and `out/responsible_ai.md`. The markdown states the version, the finding codes, and the limits.",
            ],
            "evaluation": """
The shipped file plants each failure on purpose: a missing label, an empty text, an exact duplicate, a near duplicate with a different label and a different split, and a class with a single row. Tests assert those finding codes and the ids on them. A second, in-memory fixture with two labels, two rows each, unique texts, and one split must return no findings. The responsible-AI note must include the dataset version and the sentence that this is not a fairness audit. Day 10's overlap test is a different fixture. Do not import it. If someone later confuses rider leakage with text leakage, the report wording is what keeps them apart.
            """.strip(),
            "stack": [
                "Python 3.11 or newer",
                "Standard library `hashlib`, `json`, `re`, and `unittest`",
                "No embedding model and no network call for near-duplicate detection",
            ],
            "setup": [
                "From `atlas/09-data-operations-lab/day-102-dataset-quality/`, run `python3 -m unittest discover -s tests -v`.",
                "Run `python3 dataset_quality.py --notes data/notes.jsonl --metadata data/metadata.json --out out`.",
                "Open `out/quality.json` and confirm the planted finding codes are present.",
                "Open `out/responsible_ai.md` and confirm it names the version and declines a fairness claim.",
                "The command exits 1 when findings exist, after the files are written. A clean fixture, used in tests, exits 0.",
            ],
            "done": [
                "The sample report contains incomplete rows, an exact duplicate, a near duplicate, a label conflict, cross-split leakage, and an under-represented class.",
                "Exact pairs are not double-counted as near pairs.",
                "Same-split duplicates are not labeled as leakage.",
                "The clean fixture produces no findings.",
                "The responsible-AI note names the version and states that the file has no demographic attributes and is not a fairness audit.",
                "Required metadata keys are enforced. A missing license fails the run before pairing starts.",
            ],
            "ahead": """
The full pair loop is honest and quadratic. The follow-on blocks comparisons: only pairs that share a token of at least four characters are scored for near-duplicates. The planted brake-lever pair still shares long tokens and must still be found. Two short notes that share no long token must not be compared, and the report records how many pairs the block skipped. A second follow-on pins `content_sha256` in metadata to the file bytes. A one-character edit with an unchanged hash is a `metadata-stale` finding. That is metadata management, not a new model card product. Day 76's immutable eval ids stay where they are.
            """.strip(),
        },
        {
            "day": 103,
            "slug": "multi-agent-ops",
            "title": "Multi-Agent Data Operations Automation",
            "level": "Advanced",
            "summary": "Run intake, classification, validation, exceptions, and reporting as separate stages, each with a narrow context packet.",
            "concept": """
Day 101 can label a note and Day 102 can say the table is unfit. An operations workflow has to run those jobs in order, keep their failures, and write one report a person can read. This project splits that work into five stages: intake, classification, validation, exception handling, and operational reporting. Each stage is a function with its own instruction string. The orchestrator does not hand a stage the previous stage's instruction or the full raw history. It hands a context packet: batch id, the rows that stage is allowed to see, and the summary counts it needs. Day 56 passed a handoff file between two roles. Day 57 drew a state table. Day 82 made a mart safe to rerun. This day uses a fixed stage order, overwrites the batch report instead of appending, and calls the Day 101 and Day 102 programs as libraries. It does not reimplement Jaccard or kappa.
            """.strip(),
            "approach": """
Intake drops rows that lack an id or a non-empty text and records them as rejections. Classification calls Day 101's router with the deterministic client and the same 0.75 threshold. It never receives the reference label, and it does not receive quality findings, because those do not exist yet. Validation builds a frame of accepted rows with the predicted label and a single split value, then calls Day 102. Exception handling lists intake rejections, review-routed ids, and quality finding codes. It does not delete them and it does not relabel. Reporting writes counts that must add up: input equals intake rejections plus classified rows, and classified equals auto-accepted plus queued. A stage that raises stops the run. Later stages do not run, and the status is failed. Running the same batch twice overwrites `out/<batch_id>.json` and yields the same bytes.
            """.strip(),
            "components": [
                ("Intake stage", "Required id and text. Rejected rows never reach the classifier."),
                ("Classification stage", "Day 101 router and deterministic client, on a packet with no reference labels."),
                ("Validation stage", "Day 102 checks on accepted rows only."),
                ("Exception stage", "Rejections, review queue ids, and quality findings, kept rather than dropped."),
                ("Report stage", "Counts that add up, written per batch id so a rerun overwrites."),
            ],
            "flow": [
                "Read a batch file of notes. The sample includes an empty text, a vague note, a clean pair, and an exact duplicate.",
                "Run intake. Hold rejected rows out of every later packet.",
                "Build the classification packet and call Day 101. Record the instruction id for that stage.",
                "Build the validation frame from accepted rows and call Day 102. Do not pass rejected ids.",
                "Collect exceptions from the three upstream summaries.",
                "Write the operational report. If a stage raises, stop and record the failed stage name.",
            ],
            "evaluation": """
The sample batch is the test fixture. One row has empty text and must be intake-rejected, absent from the validation id list. One vague note must be queued by Day 101's threshold. Two rows share exact text, so Day 102 must report an exact duplicate and must not be required to report split leakage, because the batch uses one split. Report counts must satisfy input = rejected + classified and classified = auto-accepted + queued. A second run writes identical bytes. A client that raises during classification leaves status failed and does not mark the report stage complete. The classification packet's keys are batch id, records, and threshold. It does not contain the validation instruction or a quality-finding list.
            """.strip(),
            "stack": [
                "Python 3.11 or newer",
                "Day 101 `annotate.py` and Day 102 `dataset_quality.py`, loaded by path",
                "Standard library `json`, `importlib`, and `unittest`. No paid API",
            ],
            "setup": [
                "From `atlas/09-data-operations-lab/day-103-multi-agent-ops/`, run `python3 -m unittest discover -s tests -v`.",
                "Run `python3 orchestrate.py --batch data/batch.jsonl --out out`.",
                "Open `out/batch-07.json` and check the counts and the exception ids.",
                "Run the command again and confirm the file bytes do not change.",
                "Days 101 and 102 must stay importable beside this folder. Do not copy their scoring code into this file.",
            ],
            "done": [
                "The sample run queues the vague note, rejects the empty text, and reports the exact duplicate.",
                "Rejected ids are absent from the validation id list.",
                "Report counts add up, and a second run matches the first byte for byte.",
                "The classification packet does not include quality findings or the reference label.",
                "A raising client stops the run at classification and does not complete reporting.",
                "kappa and Jaccard are computed in Days 101 and 102, not reimplemented here.",
            ],
            "ahead": """
The report stage currently trusts the counts the earlier stages put in their summaries. The follow-on recomputes those counts from the row lists and refuses to write a successful report if the summaries disagree with the lists. Fixture a stubbed classification summary that claims zero queued rows while the row list contains a review route. The run must finish as failed with reason `count-mismatch`, and it must not overwrite a previous good report for that batch id. The control is a checksum between stages, not a new agent and not a second copy of the Day 82 mart.
            """.strip(),
        },
    ],
}
