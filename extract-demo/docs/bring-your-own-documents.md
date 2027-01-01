# Bring your own documents: one 10-K, end to end

This page runs the demo on documents you supply. The example is a public 10-K, Workday, Inc.'s annual report, and the
steps are:
1. fetch the filing and save it as text;
2. write the subjects file;
3. choose a bundle and a document type;
4. extract;
5. check an edge against its sentence;
6. score against the sample answer key;
7. edit one bundle value;
8. extract again;
9. see what changed.

The same steps work for any documents. Only the bundle choice and the answer key are specific to filings.

**Which version the outputs are from.** The commands are for this branch. The printed outputs and counts for the Workday
filing are the **earlier version's** (kgspin-core `v0.3.3` or before): we did not repeat that run on this branch, so
expect other counts, hashes and edge ids. The edit in step 7 was checked to compile on this branch.

**Caveats:**
- **The shipped bundles are examples, of modest and uneven quality.** Each extracts only its own relations. The finance
  example has six: `acquired`, `divested`, `offers`, `competes_with`, `is_subsidiary_of` and `holds_position_at`.
  Documents about another domain need another bundle, which this repository does not cover.
- **The scores are in-sample.** The finance bundle was fitted on the sample key's eight filings and one more, against an earlier version of the key.
- **Your numbers will differ from ours.** Your text of the filing will not be byte-for-byte ours, so expect your
  counts to differ by a few.
- **A bundle is a file intended to be driven by agentic workflows the developer builds.** The hand edit in step 7
  shows what one value does; it is not a way to improve the bundle.

All commands run from `kgspin-examples/extract-demo/`, with kgspin-core and kgspin-blueprint cloned next
to kgspin-examples:

```bash
PY=$PWD/../../kgspin-core/.venv/bin/python
BP=$PWD/../../kgspin-blueprint
```

## 1. Fetch the filing and save it as text

The filing is Workday, Inc.'s 10-K, EDGAR accession number `0001327811-26-000014`. Find it with EDGAR full-text
search, <https://www.sec.gov/edgar/search/>, and open its main document. The SEC asks automated clients to identify
themselves: if you download with a script, set a User-Agent with **your own** name and e-mail address, and keep under
its rate limit (see the SEC's "Accessing EDGAR Data" page).

Save the document's text as one UTF-8 `.txt` file. The sample answer key covers the whole filing, so keep all of it:
- **In a browser:** select all, copy and paste into a text file.
- **Or convert the downloaded HTML** with any HTML-to-text tool.

Put it in a folder of its own, outside this repository:

```text
~/my-docs/workday/
  workday-10k.txt
```

**A shorter run.** You can keep only a section, for example Item 1, "Business". The run is then about a minute
instead of about seven. The key still counts the whole filing's facts, so recall will be low: most facts are in
sections you left out.

## 2. Write the subjects file

Every passages folder needs a `protagonists.json`. It names each `.txt` file's subject (`main_entity`): for a
filing, the filer as its cover page names it, with any short forms the text uses (`aliases`):

```json
{"workday-10k.txt": {"main_entity": "Workday, Inc.", "aliases": ["Workday"]}}
```

- **Every `.txt` file needs an entry**, or `extract` stops and names the file that has none.
- **Aliases are optional**; write `[]` for none. An alias is used only when it is a single word of at least 3 letters.
- **Words such as "we", "our" and "the Company" resolve to the subject**, when the bundle declares them. The finance
  example does.
- **The subject's name or an alias must appear in the text.** Otherwise the file runs with no subject, and `extract`'s
  `passages_with_title_subject` count shows it.

## 3. Choose a bundle and a document type

| Option | What | For a 10-K |
|---|---|---|
| `--bundle` | The compiled bundle: the entity types and relations to extract, and the settings that drive them. | `$BP/examples/financial.compiled.json` |
| `--genre` | The document type: how the text is cut into sections and sentences. | `$BP/references/genres/sec_filing.GENRE.yaml` |

kgspin-blueprint ships two example bundles in `examples/`:
- the finance example (`financial`);
- one for Wikipedia-style passages (`twowiki`, which this demo uses).

It also ships document types in `references/genres/`:
- `sec_filing`;
- `news_article`;
- `press_release`;
- `earnings_call_transcript`;
- `corporate_blog`;
- `corporate_documentation`;
- `journal_article`;
- `arxiv_paper`;
- `scholarly_abstract`;
- `clinical_trial`.

Pick the document type closest to your text. Pick the bundle whose relations are the facts you want.

## 4. Extract

```bash
$PY demo.py extract --bundle $BP/examples/financial.compiled.json \
    --genre $BP/references/genres/sec_filing.GENRE.yaml \
    --passages ~/my-docs/workday --out workday.json
```

- **First run:** add `--allow-model-download` to fetch the models.
- **The run:** the demo's two flows, `discovery_deep` and `fan_out_deep`, merged.
- **Our run** of this filing took 6.6 minutes on an Apple M4 Pro, CPU only, with the models cached. Its peak memory was
  4.3 GB. It printed:

```text
loading models and running discovery_deep + fan_out_deep on 1 passages (in parallel) ...
   226.8s  discovery_deep  workday-10k                     40 entities   58 relationships
   393.3s  fan_out_deep    workday-10k                      3 entities    2 relationships
graph   workday.json
sha256  b9050ddd0227c72a7b460231df60345fc0e36af86f6393f33f46c2ca704f5967
passages                      1
passages_with_title_subject   1
entities                      41
distinct_entities             41
relationships                 59
distinct_predicates           5
edges_with_source_span        0.983
wall_s                        394.3
```

## 5. Check an edge against its sentence

Every edge in `workday.json` has an `id`. `show-edge` prints the edge's sentence with the matched span between
`[[ ]]`:

```bash
$PY demo.py show-edge efe52b47d3 workday.json --passages ~/my-docs/workday
```

```text
edge      efe52b47d3
passage   workday-10k.txt
triple    workday inc --acquired--> pipedream inc   (raw, as extracted)
span      {'char_start': 22704, 'char_end': 22934, 'surface_start': None, 'surface_end': None}
sentence  [[We also selectively acquire companies that are consistent with our design principles, existing product set, corporate strategy, and company culture, such as our acquisitions of Flowise, Paradox, Sana, and Pipedream in fiscal 2026.]]
```

## 6. Score against the sample answer key

```bash
$PY demo.py score workday.json --gold answer-keys/answer-key.json --filing WDAY
```

```text
score: workday.json against the answer key answer-keys/answer-key.json, filing WDAY 0001327811-26-000014
right relations  14 of 60   (recall 0.233)
pairs found      14 of 60   (the two names joined by an edge of any relation)
precision        0.224   (13 of 58 edges of the key's relations match a fact)
f1               0.229
note: precision against a key that does not list every true fact is a LOWER BOUND: an edge with no fact may still be right
note: 16 of the 60 facts carry a known-issue code (answer-keys/README.md); they are counted like the others
```

`score --gold` then lists three things:
- the facts it missed, each with the key's passage for it;
- the edges that match no fact, each with its sentence;
- the facts the key marks as known issues.

Read the "no fact" edges before you call them wrong: precision against a key that leaves out true facts is a lower
bound. The matching rule is in `docs/answer-key-format.md`.

**This is not the published four-flow number.** The sample key's eight filings score 194 of 496 right
relations with this demo (201 of 496 pairs). In our own four-flow run, on an earlier build of the bundle and engine,
they scored 207 of 496; this demo runs two of the four flows (`discovery_deep` and `fan_out_deep`) and scores 194.

*2026-12-12:* `demo.py` now drops trademark signs (™ ® ℠ © ℗) from names before it folds them. It used to spell ™
out as the letters "TM", so Intel's "Intel® Arc™" became the node `intel arctm` and missed the key's "Intel Arc".
Before this change these figures were 193 and 200 pairs; the graph of the default demo is unchanged.

## 7. Edit one bundle value

Read the "no fact" edges from step 6. Eighteen of them come from one sentence, the filing's trademark notice:

```text
Workday, the Workday logo, Flowise, Paradox, Sana, Pipedream, Adaptive Planning, Peakon, VNDLY, HiredScore,
Conversational ATS, VIBE, and Evisort are trademarks of Workday, Inc., ...
```

From it the run made edges such as `evisort inc --offers--> vibe` and `pipedream inc --offers--> peakon`: every
acquired company in the list "offers" every product in it. The notice says Workday owns the marks, not that Evisort
offers VIBE.

The bundle's `offers` relation lists "trademarks of" among its cues, the phrases that point to the relation in a
sentence. The edit removes that one cue:

```bash
cp $BP/examples/financial.yaml /tmp/workday-edit.yaml
# delete the two lines marked below, by hand, then:
diff -u $BP/examples/financial.yaml /tmp/workday-edit.yaml
(cd $BP && $PY -m scripts.compiler.compile --instance /tmp/workday-edit.yaml --output /tmp/workday-edit.json)
```

```diff
@@ -830,7 +830,5 @@
         weight: 1.0
       - token: offers
         weight: 1.0
-      - token: trademarks of
-        weight: 1.0
       - token: introduced
         weight: 1.0
```

## 8. Extract again

```bash
$PY demo.py extract --bundle /tmp/workday-edit.json \
    --genre $BP/references/genres/sec_filing.GENRE.yaml \
    --passages ~/my-docs/workday --out workday.edited.json
```

## 9. See what changed

```bash
$PY demo.py diff workday.json workday.edited.json
$PY demo.py diff workday.json workday.edited.json --all --json changes.json
$PY demo.py score workday.edited.json --gold answer-keys/answer-key.json --filing WDAY
```

- **`diff`** lists every edge added (`+`) and removed (`-`), each with its sentence, then the counts.
- **`--all`** also lists the unchanged edges (`=`). Where an unchanged edge now comes from another sentence, it adds
  `~ sentence changed`.
- **`--json changes.json`** writes the same three lists for a script.

```text
- [75c1480e2d] evisort inc --offers--> adaptive planning   (workday-10k.txt)
- [65aa8116c3] evisort inc --offers--> conversational ats   (workday-10k.txt)
- [825a78c9f4] evisort inc --offers--> flowise   (workday-10k.txt)
...
- [191ae9456b] pipedream inc --offers--> vibe   (workday-10k.txt)
- [614224eba0] pipedream inc --offers--> vndly   (workday-10k.txt)
0 added, 18 removed, 41 unchanged
```

(`diff` also prints each edge's sentence; they are left out here, and 13 of the 18 lines are cut. All 18 come from
the trademark notice: Evisort, HiredScore and Pipedream, each with the same six products.)

**What moved:**
- **The 18 edges from the trademark notice went,** and nothing else changed. None of the 18 was a fact in the key.
- **Workday's own `offers` edges stayed,** including Peakon, VNDLY and Adaptive Planning, still from the trademark
  notice: the notice names Workday, Inc. as the owner, and that is enough without the cue.
- **`score --gold`:** right relations 14 of 60 before and after; precision 0.224 → 0.325 (13 of 40 edges). Both are
  in-sample on one filing.
- **One filing is not enough to keep an edit.** This one helped here; run it on other filings and compare before you
  keep it.

## Your own documents, in short

1. Make a folder of `.txt` files (UTF-8).
2. Add a `protagonists.json` with one entry per file.
3. Choose `--bundle` and `--genre`.
4. Run `extract`, then check its edges with `show-edge`.
5. To score, write an answer key in the format of `docs/answer-key-format.md`; `prompts/write-an-answer-key.md`
   drafts one.
6. Run `score --gold`.
