# extract-demo: a knowledge graph from eight Wikipedia passages, run from clones

By default it runs with no LLM, on CPU. The same demo can also run an LLM pipeline on the same passages
(`docs/agentic-runs.md`) and score any graph against an answer key.

**This is the `experimental` branch.** The commands and the outputs on this page are for the experimental engine and
bundles. The video, and any output marked "earlier version", are from kgspin-core `v0.3.3` or before; to run that, see
[Running the earlier version](#running-the-earlier-version).

## Demo (2 min 13 s)

https://github.com/user-attachments/assets/3817a236-e57c-4f77-b6ad-d1d0ad0ac44f

A recording (the same file is in this folder as `media/demo.mp4`) of a coding agent running `PROMPT.md` (see "The
quick way" below) on two of the demo's passages:
- **KGSpin deterministic, twice:** the identical graph both times.
- **KGSpin agentic, twice:** a different graph each run. The dashboard in the video labels it "LLM pipeline".
- **Scored:** both pipelines against one answer key.
- **Traced:** one edge that changed between the two agentic runs, back to its sentence.

The waits are sped up and marked on screen, and a clock shows the real time (about nine minutes). One window resize
is cut; the outputs are untouched. The scores are in-sample: the two passages are from the training split.

**The numbers in the video are from that one recorded run.** KGSpin agentic gives different numbers on every run, so
yours will differ from the video's, and from one run to the next. The video was made with the earlier version, so
KGSpin deterministic's graph and scores differ from it too on this branch.

## The quick way: one prompt to a coding agent

`PROMPT.md` is a plain-text prompt for any coding agent that can run commands in a terminal. Its setup half clones
and installs everything and downloads the models; its run half takes two passages that share an entity through the
deterministic pipeline twice and an LLM pipeline twice, joins each run's passages on their shared entities, compares
the runs, scores each against one answer key, traces one edge to its sentence, and fills `dashboard.template.html`
into one page. Every number on the page is copied from a command's output.

- **It needs an LLM provider key** in your environment (`docs/agentic-runs.md`). In our runs the two LLM runs cost
  about USD 0.005 together, and each took 4 to 7 minutes.
- **The steps below are the same commands by hand.** The bundle-edit and refused-edit walkthroughs stay in "Edits"
  below and in `docs/edit-a-bundle.md`.

## The default demo by hand

Eight passages, no LLM, from fresh clones side by side. This is not what the video shows; it is the run the rest of
this README describes:

```bash
git clone --branch experimental https://github.com/kgspin/kgspin-core.git
git clone --branch experimental https://github.com/kgspin/kgspin-blueprint.git
git clone --branch v0.1.1 https://github.com/kgspin/kgspin-loom.git
git clone --branch experimental https://github.com/kgspin/kgspin-examples.git
git -C kgspin-core checkout -q 3a84627f84225bbeeebdbf820a78c849991c1fd9
git -C kgspin-blueprint checkout -q a09a749b0bfe856d18b126e516e949ac157ad1b3
cd kgspin-core && uv sync && cd ..
cd kgspin-examples/extract-demo
PY=$PWD/../../kgspin-core/.venv/bin/python
BP=$PWD/../../kgspin-blueprint
$PY demo.py extract --python $PY --blueprint $BP --allow-model-download   # 1. build graph.json (first run downloads models)
$PY demo.py compare graph.saved.json graph.json                           # 2. the shipped graph vs yours: IDENTICAL
$PY demo.py score                                                         # 3. precision / recall / F1 (in-sample)
$PY demo.py show-edge 8e19dba7cb                                          # 4. one edge, its sentence, the span marked
$PY demo.py compare graph.json graph.edited.json                          # 5. what one changed cue does (see Edits)
$PY demo.py make-records                                                  # 6. (optional) canonical records from the titles
$PY demo.py resolve --loom ../../kgspin-loom/src                          # 7. (optional) raw + canonical names
$PY demo.py diff graph.json graph.resolved.json                           # 8. (optional) same edges, canonical ends shown
```

- All four are cloned side by side. The two `checkout` lines pin the commits the outputs on this page were made with,
  because the branches move. kgspin-core's `uv sync` installs kgspin-interface from its public repository, at the
  commit pinned in kgspin-core's `pyproject.toml` (`[tool.uv.sources]`). kgspin-loom is used only by the optional
  resolve step (step 7) and by `PROMPT.md`.
- `--allow-model-download` lets the runner fetch the models it uses from their publishers, on the first run only:
  about 3.4 GB, which takes extra time. These are third-party weights; see kgspin-core's README, "Models". After
  that a run takes around a minute, reading them from the local cache.
- `--python` and `--blueprint` repeat `demo.py`'s defaults in this layout. They are written out here in full.
- Step 7 imports kgspin-loom. Pass `--loom` with a checkout's `src` folder, or omit it if loom is installed in the
  venv.

- **Requirements:** no LLM, no API key, CPU only. (The agentic pipelines are the exception: they call an LLM; see
  `docs/agentic-runs.md`.)
- **Systems:** tested on macOS (Apple silicon). On Linux, the install and quickstart are checked on Ubuntu in CI, and
  parts of the pipeline have run on cloud Linux machines. Linux and Windows should work but are untested end to end.

## The default run, step by step

| step | command | time |
|---|---|---|
| 1. run one extraction | `demo.py extract` | around a minute with the models cached, both pipelines in parallel |
| 2. while it runs, walk through a triple in the SAVED graph | open `graph.saved.json` in an editor; search for `8e19dba7cb` | — |
| 3. compare the saved graph with the one just produced | `demo.py compare graph.saved.json graph.json` | 0.03 s |
| 4. what one changed cue does (made beforehand) | `demo.py compare graph.json graph.edited.json` | 0.03 s |
| 5. a bad edit, refused | see **Edits** below | under a second |

- **Machine time:** around a minute in all, on an Apple M4 Pro, CPU only, with the models already cached. The first
  run also downloads the models, which takes extra time.
- **Memory:** on the earlier version each runner process peaked at 3.1–3.6 GB, about 6.5–7 GB for the two together. Not
  measured again on this branch.

```
$ python demo.py extract
loading models and running discovery_deep + fan_out_deep on 8 passages (in parallel) ...
    20.4s  discovery_deep  gary-sinyor                      6 entities    4 relationships
    20.7s  fan_out_deep    gary-sinyor                     11 entities   10 relationships
    ...
    32.6s  fan_out_deep    the-adventurer-magazine          0 entities    0 relationships
graph   graph.json
sha256  05dc456078818e3ca55ba5017c59258d5b812bbe38514c22aea604ac76b4b7a7
passages                      8
passages_with_title_subject   8
entities                      56
distinct_entities             53
relationships                 55
distinct_predicates           14
edges_with_source_span        1.0
wall_s                        32.8

$ python demo.py compare graph.saved.json graph.json
graph.saved.json         sha256 05dc456078818e3ca55ba5017c59258d5b812bbe38514c22aea604ac76b4b7a7
graph.json               sha256 05dc456078818e3ca55ba5017c59258d5b812bbe38514c22aea604ac76b4b7a7
IDENTICAL: same passages, entities and edges
```

Further runs gave the same hash as the one recorded in `graph.saved.json` (`content_sha256`, `05dc4560…b7a7`), with the
default bundle and no other option.

```
$ python demo.py score
score: in-sample (training data); passages and gold facts are from the 2WikiMultihopQA training split
gold: gold-exhaustive.json, written by an AI reader with the edges in view; 23 verdicts checked by a person
gold_facts      49
edges           55
edges_true      34
edges_false     18
edges_ambiguous 2
edges_unjudged  1
gold_recovered  32
precision       0.654   in-sample (training data)
recall          0.653   in-sample (training data)
f1              0.653   in-sample (training data)

note: 1 of this graph's 55 edges carry no verdict in gold-exhaustive.json (it judged the earlier graph's edges), so the rows above undercount; scored by triple against its 49 gold facts instead:
triple_gold_facts     49
triple_edges_scored   55
triple_matched        28
triple_precision      0.509   in-sample (training data)
triple_recall         0.571   in-sample (training data)
triple_f1             0.538   in-sample (training data)
note: by triple, a true edge the 49 facts do not list counts against precision (a lower bound)

$ python demo.py show-edge 8e19dba7cb
edge      8e19dba7cb
passage   stiff-upper-lips.txt
triple    stiff upper lips --directed_by--> gary sinyor   (raw, as extracted)
```

**Against the earlier version,** on the same eight passages:

| | this branch | earlier version (kgspin-core `v0.3.3`, kgspin-blueprint `v0.2.2`) |
|---|---|---|
| graph hash | `05dc4560…b7a7` | `c50e25e2…ea9e` |
| entities / edges | 56 / 55 | 54 / 54 |
| edge verdicts: true / false / ambiguous / not judged | 34 / 18 / 2 / 1 | 35 / 17 / 2 / 0 |
| precision, recall, F1 by verdict (in-sample) | 0.654, 0.653, 0.653 | 0.673, 0.653, 0.663 |
| gold facts matched by triple, of 49 | 28 | 30 |

- **51 edges are in both graphs; 4 are new and 3 are gone.** Of the three gone, the verdicts call two true and one false.
- **Dr. Sextus Barbour has one name instead of two.** The earlier graph held him as "sextus barbour" and as "dr sextus
  barbour". This branch's holds only "dr sextus barbour": the bundle keeps a title in a name. That accounts for the
  three edges gone and two of the four new ones:
  - his membership of the Barbour political family (true) and his employment by the Supreme Court (false: that was his
    father) are now under the name with the title;
  - his nationality, which the earlier graph held under both names, is now there once.
- **The third new edge** is a false one: *Ramesses II* `buried_in` Beit el-Wali. Its sentence says only that inscriptions
  there commemorate his expeditions; the passage says he was buried in the Valley of the Kings.
- **The fourth new edge** is *LucasArts Entertainment Company LLC* `has_nationality` American. It has no verdict, so the rows
  by verdict cover 54 of this branch's 55 edges.
- **The two edges under the new name** keep the verdicts of the same facts, from the same sentence, under the old one
  (`gold-exhaustive-NOTE.md`). The rows by triple compare names as written, so there they count as not matched.
- **The newer engine adds one true edge and one false edge.** This page was first written for an earlier commit of this
  branch's engine, `0146ee22`, whose graph had 53 edges. The commit pinned above keeps all 53 and adds two:
  - a true one: *Philip Pendleton Barbour* `member_of` the Supreme Court of the United States, which the earlier version
    also found;
  - a false one: *Ramesses II* `buried_in` Beit el-Wali, described above.

  With them, precision went from 0.66 to 0.654, recall from 0.633 to 0.653 and F1 from 0.646 to 0.653.
- Eight passages show how the demo works; they do not measure one version against the other.

## Running the earlier version

The version before this branch, with its own saved graph, edits and outputs, is this repository at commit `4641e30c3e9c8acb55bfe7b23af4e21fbfb699c9`. It
needs the releases it was made with. In an empty folder:

```bash
git clone --branch v0.1.1 https://github.com/kgspin/kgspin-errors.git
git clone --branch v0.59.1 https://github.com/kgspin/kgspin-interface.git
git clone --branch v0.3.3 https://github.com/kgspin/kgspin-core.git
git clone --branch v0.2.2 https://github.com/kgspin/kgspin-blueprint.git
git clone --branch v0.1.1 https://github.com/kgspin/kgspin-loom.git
git clone https://github.com/kgspin/kgspin-examples.git
git -C kgspin-examples checkout -q 4641e30c3e9c8acb55bfe7b23af4e21fbfb699c9
cd kgspin-core && uv sync && cd ..
```

Then follow that checkout's own `extract-demo/README.md`; its graph hash is `c50e25e2…ea9e`. Do not mix the two versions:
each engine refuses the other's compiled bundles.

## The graph file, and what the hash covers

`graph.saved.json` was made by the same `extract` command. It reads top to bottom:
- **The header:**
  - the graph hash (`content_sha256`);
  - the bundle's sha256 and the engine's label for it;
    - Recompiling the YAML with this branch's kgspin-core gives the shipped bundle (`a2ce28ca…`) byte for byte. The bundle
      records the engine it was compiled with in `compile_provenance.engine`: its version, and its commit only when
      that kgspin-core was installed from a git URL; compiled with another kgspin-core, its sha256 differs.
    - The graph's content hash is unaffected (`compare` still says IDENTICAL); to compare two bundles, compare their
      JSON without that field.
  - the engine (kgspin-core version, and the checkout's git revision: `null` when the checkout is not a git
    repository). On the experimental branch the version still reads 0.3.3, so go by the revision;
  - the flow names and each flow's sha256.
- **The passages:** each with its own sha256 and the subject it ran with.
- **The entities.**
- **One block per edge:**
  - the passage, the triple, the sentence and its span;
  - the flows that produced it;
  - the confidence and the evidence that fired (each producer's confidence, weight and mass, and the admission mass
    against its floor);
  - the rule and ledger event that admitted it;
  - `fields`, where the bundle declares relationship fields and the sentence states one: the finance example's date
    (`when`) and `tense`. The 2Wiki bundle declares none.

**The walk-through edge, `8e19dba7cb`:** *Stiff Upper Lips* `directed_by` *Gary Sinyor*, from "Stiff Upper Lips is a
1998 film directed by Gary Sinyor and starring Sean Pertwee, …".
- It links two of the eight passages: its object is the subject of `gary-sinyor.txt`.
- Both pipelines found it, at confidence 0.9982.
- The gold judges it true, and so did the person who checked it.

**The hash covers what the graph says, not how sure the engine was.**
- **Covered:** the passages, the entities, and each edge's triple, sentence, span and flows.
- **Not covered:** timings, paths, the confidences and the other provenance fields (evidence, rule, ledger event).
  Those are shown in the file, rounded to 4 decimals.
- **Why:** leaving them out means two machines whose models differ only in their last digits still produce the same
  hash, so `graph.saved.json` compares IDENTICAL on another machine with the same versions.
- `test_demo.py` checks that two runs give the same hash.

## Edits: one changed cue, and one the tooling refuses

Both edits are made to a copy of the shipped YAML, `examples/twowiki.yaml` in kgspin-blueprint. The
diffs are in `edits/`. A compiled bundle is never edited by hand: it is rebuilt with blueprint's own compiler.

**The commands, continuing the demo by hand above** (in the same shell, so `PY` and `BP` are set):

```bash
EDIT_HE=/tmp/edit-he.yaml; cp $BP/examples/twowiki.yaml $EDIT_HE && patch -s $EDIT_HE < edits/remove-he.diff
EDIT=/tmp/edit.yaml; cp $BP/examples/twowiki.yaml $EDIT && patch -s $EDIT < edits/bad-edit-symmetric.diff
diff $BP/examples/twowiki.yaml $EDIT_HE
$PY demo.py compare graph.json graph.edited.json
cd $BP
diff examples/twowiki.yaml $EDIT
PYTHONDONTWRITEBYTECODE=1 $PY -m scripts.compiler.compile --instance $EDIT --output /tmp/edit.json
```

- `PY` and `BP` are absolute paths because the last two commands run from `$BP`.
- `graph.edited.json` ships with the demo: it was extracted beforehand with the bundle compiled from `$EDIT_HE` (see
  the first edit below).
- The last command is refused by design, and writes nothing.

**One changed cue (`edits/remove-he.diff`):** remove `he` from the 12 self-reference words.
- **What it means:** "He" no longer stands for the passage's subject.
- **Graph:** `graph.edited.json` was extracted beforehand with the bundle compiled from that copy, so step 4 of the
  default run above needs no second extraction.
- **The result:** six edges disappear, each read from a sentence that calls its subject "He":

  ```
  $ python demo.py compare graph.json graph.edited.json
  ...
  - [c3cba0c823] the unseen --created_by--> gary sinyor   (gary-sinyor.txt)
        In 2017 he wrote, directed and produced a psychological thriller "The Unseen".
  - [a6b03e0b61] new kingdom --founded_by--> ramesses ii   (ramesses-ii.txt)
        He is often regarded as the greatest, most celebrated, and most powerful pharaoh of the New Kingdom.
  ...
  0 added, 6 removed, 49 unchanged
  ```

- **The cue cuts both ways:** the verdicts call two of the six true and four false.
- **One fact survives the edit:** *Philip Pendleton Barbour* `member_of` Congress is then read from "Barbour returned to
  Congress in 1827…" instead of from the "He served…" sentence: the flows resolve the surname to the subject.

**A bad edit, refused (`edits/bad-edit-symmetric.diff`):** add the retired key `symmetric: false` under
`relationships.spouse_of`. The schema no longer declares it, so the compiler refuses it as an undeclared key, in under
a second, names the key, exits 2 and writes nothing:

```
REFUSING to compile edit.yaml: compile.check: 1 error(s) against schema 6.3.57, the errors `lint` reports:
  ERROR  edit.yaml/relationships/spouse_of/symmetric: key.undeclared: `relationships.spouse_of.symmetric` is not declared in schema 6.3.57
  no output written to /tmp/edit.json
```

A misspelt key (`defintion` for `definition`) is refused the same way, by both commands:
- the linter (`scripts.compiler.conformance`) exits 1 with
  ``ERROR  edit.yaml/relationships/spouse_of/defintion: key.undeclared: `relationships.spouse_of.defintion` is not declared in schema 6.3.57``;
- the compiler exits 2 with the same `key.undeclared` line and writes nothing.

Both commands run the same check first and list every problem it finds in the file at once; the compiler refuses
when that check reports an error.

**The commands.** Start in this folder, with the clones side by side as in "The default demo by hand"; `$PY` is
kgspin-core's Python. The linter and the compiler run from the kgspin-blueprint clone. The new graph goes to `/tmp`, so
the shipped `graph.edited.json` is left as it is:

```bash
PY=$PWD/../../kgspin-core/.venv/bin/python
cd ../../kgspin-blueprint
cp examples/twowiki.yaml /tmp/edit.yaml        # then apply one diff from edits/ to /tmp/edit.yaml
PYTHONDONTWRITEBYTECODE=1 $PY -m scripts.compiler.conformance /tmp/edit.yaml                       # the linter
PYTHONDONTWRITEBYTECODE=1 $PY -m scripts.compiler.compile --instance /tmp/edit.yaml --output /tmp/edit.json
cd -
$PY demo.py extract --bundle /tmp/edit.json --out /tmp/edit-graph.json
$PY demo.py compare graph.json /tmp/edit-graph.json
```

## The data, and what the score means

- **Passages:** 8 paragraphs from the **training split** of 2WikiMultihopQA. They are the articles behind four of
  its training questions, so several of them share entities. For example, *Stiff Upper Lips* is directed by
  *Gary Sinyor*, and *Pareherwenemef* is a child of *Ramesses II*. Titles and the Wikipedia licence (CC BY-SA 4.0)
  are in `NOTICE`.
- **`gold-exhaustive.json`:** the true facts these 8 passages state within the bundle's relations (49 facts), plus a
  verdict (true, false or ambiguous) on each edge the demo extracts.
  - **Who wrote it:** an AI reader, under the written rules in `gold-exhaustive-NOTE.md`, with the extracted edges in
    view. A person then checked 23 of the 54 edges and 3 of the 17 gold facts the demo did not find. The person
    agreed with 21 of the 23 edge verdicts and changed 2 from ambiguous to true. The rest were not checked by a
    person. These counts are of the earlier version's 54 edges; this branch's graph shares 51 of them,
    and 2 more edges keep the verdict of the same fact under another name. An AI reader judged one new edge by the same
    rules (false, not checked by a person), and one has no verdict.
  - **Precision** = true edges / (true + false) edges; ambiguous edges are left out.
  - **Recall** = gold facts recovered by a true edge / gold facts.
  - An edge of a different graph with no verdict is counted as `edges_unjudged`.
- **`gold.json`:** a random sample of training-split facts about these passages (seed 20261202), drawn as below.
  `score` falls back to it only when `gold-exhaustive.json` is absent, and then prints recall only: against a
  sample of the true facts, precision would measure the sample's sparseness, not the extraction.
  - **The draw:**
    - the training questions whose facts cite two or more passages are shuffled with `random.Random(20261202)`;
    - their passages are taken whole, question by question, until there are at least 8 (at most 12);
    - the facts are drawn from every fact on those passages with the same generator.
- **This is training data.** `score` prints every number labelled **in-sample (training data)**. The number shows
  how the demo works; it is not a benchmark result.

## Run it on a 10-K you download

The same `extract` runs on text you supply, with another bundle and another document type. kgspin-blueprint ships a
finance example bundle for US annual reports (`examples/financial.compiled.json`; see blueprint's
`examples/README.md`) and the `sec_filing` document type (`references/genres/sec_filing.GENRE.yaml`). No filing
text ships with this demo: you download one.

**1. Get a 10-K from SEC EDGAR.** Find the company's annual report (form 10-K) with EDGAR full-text search,
<https://www.sec.gov/edgar/search/>, and open its main document. The SEC asks automated clients to identify themselves:
if you download with a script, set a User-Agent with **your own** name and e-mail address, and keep under its rate
limit (see the SEC's "Accessing EDGAR Data" page). For example:

```bash
curl -A "Your Name your.email@example.org" -o filing.htm "<the document's URL from EDGAR>"
```

Then keep one or two sections as plain text, for example Item 1, "Business": open the document in a browser, copy the
section from its heading to the next item's heading, and save it as a `.txt` file (UTF-8). A whole 10-K also works,
but takes much longer (see below).

**2. Make a passages folder outside this repository**, with the text file(s) and a `protagonists.json` that names the
filer, the registrant on the 10-K's cover page, as each file's subject (`main_entity`), with any short form the text
uses (`aliases`):

```text
~/my-10k/
  item1.txt
  protagonists.json      {"item1.txt": {"main_entity": "Example Corp, Inc.", "aliases": ["Example Corp"]}}
```

The bundle resolves "we", "our", "company", "registrant" and a few more such words to that subject. The name or an
alias must appear in the text; if neither does, the passage runs with no subject (the `passages_with_title_subject`
count that `extract` prints shows how many passages got theirs).

**3. Run it**, from `extract-demo/`:

```bash
PY=../../kgspin-core/.venv/bin/python
BP=../../kgspin-blueprint
$PY demo.py extract --bundle $BP/examples/financial.compiled.json \
    --genre $BP/references/genres/sec_filing.GENRE.yaml --passages ~/my-10k --out my-10k.json
$PY demo.py show-edge <an edge id from my-10k.json> my-10k.json --passages ~/my-10k
```

- `--bundle`, `--genre` and `--passages` replace the demo's 2Wiki bundle, its news-article document type and its
  `passages/` folder. Without them, `extract` runs the demo as before.
- `show-edge` needs the same `--passages` to find the sentence.
- Edge ids are the `id` fields in `my-10k.json`.
- On a first run, add `--allow-model-download` to `extract` (see "The default demo by hand").

**What to expect.** Our run on Item 1 of one 10-K (36 KB of text, one passage), **with the earlier version**, printed
this (our file name shortened to `item1`, our paths to yours). We did not repeat it on this branch, where we ran
only a short made-up text with the finance bundle, so expect other counts:

```text
loading models and running discovery_deep + fan_out_deep on 1 passages (in parallel) ...
    55.6s  discovery_deep  item1    20 entities   29 relationships
    59.4s  fan_out_deep    item1    13 entities   24 relationships
graph   my-10k.json
sha256  <the graph's hash>
passages                      1
passages_with_title_subject   1
entities                      30
distinct_entities             30
relationships                 49
distinct_predicates           4
edges_with_source_span        1.0
wall_s                        60.4
```

- **Time:** about 60 s for that section on an Apple M4 Pro, CPU only, with the models already cached; two runner
  processes of about 3.8 GB each.
- **The edges:** `offers` 31, `acquired` 8, `is_subsidiary_of` 6, `competes_with` 4.
- **Longer text takes longer:** a whole 10-K is often ten times that section's length, so expect minutes per flow.

- **The finance bundle now reads what a sentence says of its own statement.** A fact that is denied or only supposed is left
  out. One that is over is kept, and the edge's `fields` say so: in our made-up text, "Until June 2021" gave an end date and
  the tense `past`. `show-edge` prints them. kgspin-blueprint's `examples/README.md` has the rules.
- **It needs a word-list folder,** kgspin-blueprint's `references/lexicon/relationship-fields-en-0.2.0`. `demo.py` passes it
  to the engine.

**Limits, plainly:**
- **Only the two deep flows run.** This demo runs `discovery_deep` and `fan_out_deep`, merged per passage. The finance
  bundle was also run with the two `rapid` flows in our own runs, and the demo does not run those.
- **An example bundle, with modest quality on filings, uneven by relationship type.** In our run, the acquisitions
  named in the text and the competitors it lists came out right. But a list of trademarks produced a run of wrong
  `offers` and `is_subsidiary_of` edges, and a partnership was read as a subsidiary. Read each edge against its
  sentence (`show-edge`) before you rely on it.
- **An answer key for eight filings.** `answer-keys/` holds the facts of eight 10-Ks. The finance bundle was fitted
  on these eight filings and one more, against an earlier version of this key, so scores against it are in-sample. `score --gold` scores a graph against it; see
  `docs/bring-your-own-documents.md` (one filing, end to end) and `docs/answer-key-format.md`.
  `make-records` and `resolve` still work only on the demo's own passages (their titles file).
- **No saved graph to compare with.** `extract` prints the graph's hash as usual, but this demo ships no saved graph
  for your filing.

**Other pipelines, an LLM, and bundle edits.**
- `docs/choosing-a-pipeline.md` lists the eight pipelines `extract --flow` can run, including two agentic ones
  that call an LLM.
- `docs/agentic-runs.md` covers the key set-up, cost and run-to-run variation.
- `docs/edit-a-bundle.md` walks through two bundle edits on these passages, one deterministic and one agentic,
  each with the `diff` it produced.
- `docs/ten-k-llm-runs.md` runs two LLM pipelines, KGSpin agentic and HippoRAG 2, on your own copies of the
  answer key's filings with one cheap OpenRouter model (`tenk_llm.py`), and scores both against the key.

**Your own documents.** `docs/bring-your-own-documents.md` walks through one 10-K end to end: fetch, the
subjects file, the bundle and document type, extract, `show-edge`, `score --gold` against the sample answer key,
one bundle edit, extract again, `diff`. `docs/answer-key-format.md` describes the key and its matching rule;
`prompts/write-an-answer-key.md` is a prompt that drafts a key for your own documents (not tested against a
model).

## Optional: resolve names to canonical records

`resolve` is a step after extraction. It takes the graph and a file of canonical records and writes
`graph.resolved.json`:
- **Entities:** every entity keeps `raw`, the surface as extracted. An entity that resolves to a canonical record
  also gains `canonical` (`id`, `name`, `type`, `rule`, `evidence`).
- **Edges:** every edge keeps its raw ends and gains `subject_canonical` and `object_canonical`.

**The records.** `make-records` builds them from the passage titles (`passages/titles.json`):
- the name is the title without a trailing parenthetical;
- the type comes from the parenthetical where it names one, else from the type the title got in its own passage;
- people are included.

The records file is a plain JSON list (`id`, `type`, `name`, `aliases`), so any source of canonical names can be
written in the same shape.

**The match.** kgspin-loom's matcher as shipped:
- an exact match after loom's normalisation, with fuzzy matching off;
- a record of the same entity type only. A node with several type labels matches when any of its labels equals the
  record's type.

`resolve` prints:
- `entities_resolved`;
- `nodes_merged_across_passages`: records resolved in two or more passages;
- the distinct node count before and after.

`diff` and `show-edge` show both names.

**ROADMAP.** Resolving names to canonical records is demo code today: a subcommand of `demo.py` over records built
from the passage titles. It is planned as an engine or kgspin-loom feature, with a pipeline flag, so that an
extraction run can resolve its entities to canonical records in the same pass, with no separate script.

## How it works

`demo.py` runs kgspin-core's own extractor on the passages in `passages/` and writes one graph:
- **Bundle:** the compiled 2Wiki bundle `examples/twowiki.compiled.json` in kgspin-blueprint, at schema 6.3.57, with 12 self-reference words (*he*, *she*,
  *his*, *her*, *him*, *the film*, *the album*, *the song*, *the band*, *the series*, *the novel*, *the company*). These
  let a pronoun or "the film" stand for the passage's subject.
- **Subject:** each passage's title is passed to the engine as the passage's subject, minus a trailing parenthetical,
  so *The Adventurer (magazine)* becomes *The Adventurer*. Person titles also carry their surname as an alias
  (`passages/protagonists.json`). An alias is used only when it is an alphabetic word of at least 3 letters that is
  not a numeral or an ordinal, so *Ramesses II* gets no alias "II".
  - Before extraction, kgspin-core's own matcher checks that the text writes the title or its alias. If it doesn't,
    that passage runs with no subject.
  - If the engine still cannot seat the subject, that passage is run again with no subject. `extract` says so when
    it happens.
- **Flows:** `discovery_deep` and `fan_out_deep` from kgspin-blueprint's `references/flows/`, the flows the 2Wiki
  benchmark runs, run **in parallel** (one runner process each). Their outputs are merged per passage exactly as the 2Wiki benchmark's deterministic arm builds its graph:
  - one node per normalised name, with every type label either flow gave it;
  - every edge of either flow, with exact duplicates kept once.

  So this is the same kind of graph the benchmark scores. `--flow discovery_deep` or `--flow fan_out_deep` runs one
  pipeline alone; the default is both, merged.

`demo.py` is standard-library Python. It calls `scripts/spec/run_extract.py` as a subprocess.

## Files

| file | what |
|---|---|
| `demo.py` | the commands (`extract`, `score` and `score --gold`, `diff`, `show-edge`; optional `make-records`, `resolve`) |
| `passages/*.txt` | the input passages |
| `passages/titles.json` | each passage's article title |
| `passages/protagonists.json` | each passage's subject: the title minus its parenthetical, with a surname alias on person titles |
| `gold-exhaustive.json` | the gold facts and the verdict on each edge of the earlier version's graph (AI-written, 23 edges checked by a person) |
| `gold.json` | the sampled gold facts (recall only) |
| `graph.saved.json` | a graph from a run of `extract` on this branch |
| `graph.edited.json` | the graph from the bundle with `he` removed from the self-reference words |
| `edits/*.diff` | the two YAML edits: one changed cue, and one the compiler refuses |
| `answer-keys/` | the sample answer key for eight 10-Ks (facts, filings, evidence passages) and its README |
| `answer-keys/two-passages/` | the answer key for the two passages `PROMPT.md` runs (from `gold-exhaustive.json`) |
| `PROMPT.md` | the one-prompt run for a coding agent: two pipelines, each run twice, into one dashboard |
| `dashboard.template.html` | the dashboard `PROMPT.md` fills (self-contained, no network) |
| `docs/bring-your-own-documents.md` | your own documents, end to end, on one 10-K |
| `docs/answer-key-format.md` | the answer key's format and matching rule |
| `docs/choosing-a-pipeline.md` | the eight pipelines and when to pick which |
| `docs/agentic-runs.md` | running an agentic pipeline: provider keys, cost, run-to-run variation |
| `docs/edit-a-bundle.md` | two bundle edits and what each changed |
| `docs/ten-k-llm-runs.md` | KGSpin agentic and HippoRAG 2 on your 10-K filings with one cheap model, scored against the key |
| `tenk_llm.py` | the two LLM pipelines on 10-K filings (`agentic`, `hipporag`, `score`); `.env.example` names its settings |
| `answer-keys/predicate-map.json` | 85 phrases mapping free-text predicates onto the finance bundle's six relations (for HippoRAG 2) |
| `test_tenk_llm.py` | model-free tests of `tenk_llm.py`: chunking, the predicate map, the reply parse, the scored graph |
| `prompts/write-an-answer-key.md` | a prompt that drafts an answer key (not tested against a model) |
| `test_demo.py` | runs `extract` twice and asserts the same hash; model-free tests of `score --gold`, `diff --all`/`--json` and the demo's pinned score |
| `NOTICE` | article titles and the Wikipedia attribution |
| `media/` | `demo.mp4`, the recording shown at the top (2 min 13 s); `demo-preview.gif`, a short silent loop from it; `poster.png`, a still frame |
