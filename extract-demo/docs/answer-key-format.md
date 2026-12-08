# The answer-key format

An answer key lists the facts a set of documents states, so that `demo.py score --gold` can say how many of them an
extracted graph found. This page describes the format and the matching rule `score --gold` applies. The sample key in
`answer-keys/` uses it. You can write your own in the same format, by hand or with the help of
`prompts/write-an-answer-key.md`.

**Caveat:** matching is exact on the folded names, one filing at a time, and a known-issue code does not take a fact out of the count. A correct edge whose names are written
differently from the key's names and aliases counts as a miss. A key that leaves out true facts makes precision look
lower than it is.

## The files

A key is three JSON files kept in one folder. `score --gold` is given `answer-key.json` and reads the other two from
beside it.

| File | What |
|---|---|
| `answer-key.json` | The facts, by filing: a JSON object whose keys are filing ids (the sample uses EDGAR accession numbers) and whose values are lists of facts. |
| `filings.json` | A list with one record per filing: `accession` (the filing id above), `company`, `ticker`, and `filer_names`, the filer's own names. The sample also records `cik`, `form` and `period`. |
| `evidence.json` | The passage each fact was read from, stored once, by id: `{"WDAY-003": {"kind": "sentence", "text": "..."}}`. |

For your own documents, a "filing" is simply one set of documents you extract into one graph. Give it any id, and
give it a `filings.json` record with the same `accession` value.

## A fact

```json
{
  "subject": "WORKDAY, INC.",
  "subject_aliases": [],
  "subject_is_filer": true,
  "predicate": "acquired",
  "object": "FlowiseAI, Inc.",
  "object_aliases": [],
  "evidence_id": "WDAY-003",
  "known_issue": null
}
```

| Field | What |
|---|---|
| `subject`, `object` | The two names, as the document writes them. Required. |
| `subject_aliases`, `object_aliases` | Other ways the document writes the same name. |
| `subject_is_filer` | `true` when the subject is the filer, the company the document is by, including when the text says "we", "our" or "the Company". The filer's own names (`company` and `filer_names` in `filings.json`) then also match the subject. |
| `predicate` | A relation name from the bundle you score with, e.g. `acquired`. Required. A fact whose relation the bundle does not have can never be found. |
| `evidence_id` | The id of the fact's passage in `evidence.json`. `score --gold` prints that passage next to each fact it missed. It is not matched. |
| `known_issue` | `null`, or one or more codes (comma-separated) naming a known limitation of the fact. A flagged fact is counted like any other; the code is printed when it is missed. The sample's codes are explained in `answer-keys/README.md`. |

## The matching rule

`score --gold` compares one extracted graph with the facts of one filing (`--filing`):

1. **Names are folded.** Each name is lower-cased, and every run of characters other than `a-z` and `0-9` becomes one
   space. *Brisel Analytics, L.L.C.* becomes `brisel analytics l l c`. Letters with accents are not letters under
   this rule: write an alias without them if the document uses both spellings.
2. **A side matches on any of its names, exactly.** The subject matches its name or any alias. When
   `subject_is_filer` is true, the filer's own names also match. The same holds for the object. A name that only
   contains another does not match it.
3. **The relation must be the same.**
4. **Either direction counts.** An edge from the object to the subject also matches.
5. **Per filing, not per sentence.** Every edge in the graph counts, whatever passage or sentence it came from. The
   key's evidence passage is shown to help you check; it is not matched.

## What `score --gold` prints

```text
right relations  <found> of <facts>   (recall)
pairs found      <found> of <facts>   (the two names joined by an edge of any relation)
precision        <p>   (<m> of <n> edges of the key's relations match a fact)
f1               <f1>
```

Then two lists: the missed facts, each with its evidence passage and any known-issue code; and the edges with no
fact, each with its sentence.

- **Right relations:** facts with at least one matching edge.
- **Pairs found:** facts whose two names are joined by an edge of any relation. This is a looser count: the right
  pair, possibly the wrong relation.
- **Precision:** edges that match a fact, over edges of the relations the key covers. Edges of a relation the key
  never uses are not counted.
- **Precision is a lower bound** when the key does not list every true fact: an edge with no fact may still be right.
  Read the "edges with no fact" list against each sentence before you call one wrong.

## One filing or many

A key may cover one filing or several. When it covers several, name the filing the graph is from, by its ticker or
its id:

```bash
$PY demo.py score workday.json --gold answer-keys/answer-key.json --filing WDAY
```

Extract each filing into its own graph and score each graph on its own. To total several filings, add their right
relations and their facts.

The demo's own `score`, without `--gold`, is unchanged. It scores the demo's eight passages against their own gold
files, by a different rule (see the README).
