# A prompt that drafts an answer key

> **NOT TESTED against a model.** This prompt has not been run against any model. Treat what it returns as a draft
> to check fact by fact, never as ground truth.

**Caveats:**
- **A model's facts are a draft.** Read every fact against its quoted passage before you score with the key. Delete
  what the passage does not state, and fix names that are not written as the document writes them.
- **Keep the bundle's relation names.** A fact with a relation the bundle does not have can never be found.
- **Mind where the text goes.** Do not paste confidential documents into a hosted model.
- **The key will be incomplete.** A model misses facts, so precision against the key is a lower bound (see
  `docs/answer-key-format.md`).

## How to use it

1. Pick the bundle you will extract with, and copy each relation's name and definition from it. The finance example's
   relations are in `kgspin-blueprint/examples/finance-10k.v6.3.48.yaml`, under `relationships:`.
2. Cut your document into parts the model can read in one go: a section, or a few pages.
3. Paste the prompt below, filling in the three slots, once per part.
4. Join the parts' facts into one `answer-key.json`. Give each fact a unique `id`, and move the quoted passages into
   `evidence.json` (see `docs/answer-key-format.md`).
5. Check every fact against its passage, as above.
6. Score: `$PY demo.py score <graph.json> --gold <your folder>/answer-key.json`.

## The prompt

```text
You are writing an answer key: the facts a document states, for testing an extraction program.

THE DOCUMENT'S FILER (the company or person the document is by or about): {FILER NAME}
Other names the document uses for it: {SHORT NAMES, e.g. "Acme", "the Company"}

THE RELATIONS. Use only these, with exactly these names. A fact must fit the relation's definition:
{RELATION NAME}: {its definition}. Subject: {subject type}. Object: {object type}.
{... one line per relation ...}

RULES
1. Write a fact only when the text states it. Do not infer, do not use outside knowledge, and leave out anything
   hedged, negated, planned-but-cancelled or hypothetical.
2. Write each name exactly as the text writes it. Put other ways the text writes the same name in the aliases.
3. When the subject is the filer, including when the text says "we", "our" or "the Company", write the filer's full
   name as the subject and set "subject_is_filer": true.
4. Quote, word for word, the shortest passage (one or two sentences) that states the fact.
5. One fact per (subject, relation, object). Do not repeat a fact for each sentence that states it.
6. If you are unsure whether a fact holds, include it with "known_issue": "<one line: why you are unsure>".
7. Answer with JSON only, in this shape:

{"facts": [
  {"subject": "...", "subject_aliases": [], "subject_is_filer": false,
   "predicate": "...", "object": "...", "object_aliases": [],
   "evidence_quote": "...", "known_issue": null}
]}

THE TEXT:
{PASTE THE PART HERE}
```

The prompt asks for `evidence_quote` inline, which is easier for a model to write. When you join the parts (step 4),
move each quote into `evidence.json` and put its id in the fact's `evidence` field.
