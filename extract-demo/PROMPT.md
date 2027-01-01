# One prompt: the same passages through two pipelines, each run twice

Give this file to a coding agent that can run shell commands in a terminal, and ask it to follow it. It runs two
passages through the deterministic pipeline twice and through an LLM pipeline twice, joins each run's passages on the
entities they share, compares the runs, traces one edge to its sentence, and fills an HTML dashboard.

Everything below is for the agent.

---

## Rules (read these first)

1. **Run only the commands listed below,** in order, from the folder each step names. You may also read files, copy
   `dashboard.template.html` and edit that copy.
2. **Every number and hash on the dashboard is copied from a command's printed output,** character for character.
   Never compute, round, estimate or recall a number yourself.
3. **Never print, echo, log or write the API key.** Check that it is set only with the command given in setup step 4.
4. **If a command fails, stop.** Say which command failed and paste its last lines. Do not retry, and do not work
   around it. A command fails when it exits with an error. An `extract` also counts as failed when it prints
   `relationships                 0`.

---

## SETUP (once)

**1. Clone the repositories side by side, in an empty folder:**

```bash
git clone --branch experimental https://github.com/kgspin/kgspin-core.git
git clone --branch experimental https://github.com/kgspin/kgspin-blueprint.git
git clone --branch v0.1.1 https://github.com/kgspin/kgspin-loom.git
git clone --branch experimental https://github.com/kgspin/kgspin-examples.git
git -C kgspin-core checkout -q 3a84627f84225bbeeebdbf820a78c849991c1fd9
git -C kgspin-blueprint checkout -q a09a749b0bfe856d18b126e516e949ac157ad1b3
```

**2. Install the engine, with the client for the LLM provider:**

```bash
cd kgspin-core && uv sync --extra openai && cd ..
```

**3. Download the models once** (about 3.4 GB; this takes a few extra minutes on the first run only):

```bash
cd kgspin-examples/extract-demo
../../kgspin-core/.venv/bin/python demo.py extract --allow-model-download --out /tmp/first-run.json
```

**4. The API key.** The person running you puts their OpenRouter key in the environment before starting you, as
`OPENROUTER_API_KEY`. Check it without printing it:

```bash
test -n "$OPENROUTER_API_KEY" && echo "key is set" || echo "key is NOT set"
```

If it prints `key is NOT set`, stop and ask the person to set it. The LLM runs below cost a fraction of a cent each on
the model named in step 2 of RUN; the person's provider account is charged.

---

## RUN

All commands run from `kgspin-examples/extract-demo/`, with:

```bash
PY=../../kgspin-core/.venv/bin/python
```

**0. The two passages.** `gary-sinyor.txt` and `stiff-upper-lips.txt` share an entity, Gary Sinyor: he directed the
film the second passage is about.

```bash
mkdir -p demo-run/picked
cp passages/gary-sinyor.txt passages/stiff-upper-lips.txt passages/protagonists.json demo-run/picked/
```

**1. The deterministic pipeline, twice:**

```bash
$PY demo.py extract --passages demo-run/picked --out demo-run/det-1.json
$PY demo.py extract --passages demo-run/picked --out demo-run/det-2.json
```

**2. The LLM pipeline, twice** (one call per passage; in our runs each LLM run took 4 to 7 minutes):

```bash
$PY demo.py extract --flow agentic_flash --provider openrouter --model meta-llama/llama-3.3-70b-instruct \
    --upstream deepinfra/turbo --passages demo-run/picked --out demo-run/llm-1.json
$PY demo.py extract --flow agentic_flash --provider openrouter --model meta-llama/llama-3.3-70b-instruct \
    --upstream deepinfra/turbo --passages demo-run/picked --out demo-run/llm-2.json
```

**3. Join each run's passages on their shared entities** (no LLM: exact name matching against records built from the
passage titles):

```bash
for R in det-1 det-2 llm-1 llm-2; do
  $PY demo.py make-records demo-run/$R.json --out demo-run/records-$R.json
  $PY demo.py resolve demo-run/$R.json --records demo-run/records-$R.json --out demo-run/$R.resolved.json \
      --loom ../../kgspin-loom/src
done
```

**4. Compare run 1 with run 2, for each pipeline:**

```bash
$PY demo.py compare demo-run/det-1.json demo-run/det-2.json
$PY demo.py diff demo-run/det-1.json demo-run/det-2.json --json demo-run/diff-det.json
$PY demo.py compare demo-run/llm-1.json demo-run/llm-2.json
$PY demo.py diff demo-run/llm-1.json demo-run/llm-2.json --json demo-run/diff-llm.json
```

**4b. Compare the two pipelines** (run 1 of each). `diff` matches an edge when its passage, subject, relation and object
are the same, with the names exactly as each pipeline extracted them:

```bash
$PY demo.py diff demo-run/det-1.json demo-run/llm-1.json
```

**5. Score every run against the answer key for these two passages,** by one rule for both pipelines:

```bash
for R in det-1 det-2 llm-1 llm-2; do
  $PY demo.py score demo-run/$R.json --gold answer-keys/two-passages/answer-key.json | head -5
done
```

**6. Trace the edge that changed between the two LLM runs to its source sentence.** Look at the output of step 4's
second `diff` (`llm-1` against `llm-2`) and take its FIRST line that starts with `+` or `-`. The edge id is the text
between `[` and `]` on that line; copy it, do not work anything out.

- **The line starts with `-`** (the edge is only in LLM run 1):
  ```bash
  $PY demo.py show-edge <the id> demo-run/llm-1.json --passages demo-run/picked
  ```
- **The line starts with `+`** (the edge is only in LLM run 2):
  ```bash
  $PY demo.py show-edge <the id> demo-run/llm-2.json --passages demo-run/picked
  ```
- **No line starts with `+` or `-`** (no edge changed between the LLM runs; the runs can still differ, for example in
  which sentence an edge was quoted from): trace one deterministic edge instead:
  ```bash
  $PY demo.py show-edge 8e19dba7cb demo-run/det-1.json --passages demo-run/picked
  ```

**7. Fill the dashboard.** Copy the template, then replace every `{{SLOT}}` in the copy with the text below, copied
from the output named:

```bash
cp dashboard.template.html demo-run/dashboard.html
```

| Slot | Copy from |
|---|---|
| `PASSAGES` | the text `gary-sinyor, stiff-upper-lips` |
| `LLM_MODEL` | the text `meta-llama/llama-3.3-70b-instruct` |
| `DET_HASH_1`, `DET_HASH_2` | step 4, the first `compare`: the first 12 characters of each `sha256` |
| `DET_SAME` | step 4, the first `compare`: `IDENTICAL` or `DIFFERENT` |
| `DET_SAME_CLASS` | `same` if `DET_SAME` is `IDENTICAL`, else `changed` |
| `LLM_HASH_1`, `LLM_HASH_2`, `LLM_SAME`, `LLM_SAME_CLASS` | the same, from the second `compare` |
| `DET_WALL_1`, `DET_WALL_2` | step 1, each `extract`: the number on its `wall_s` line, as printed |
| `LLM_WALL_1`, `LLM_WALL_2` | step 2, each `extract`: the number on its `wall_s` line, as printed |
| `DET_ADDED`, `DET_REMOVED`, `DET_UNCHANGED` | step 4, the first `diff`: its last line, `N added, N removed, N unchanged` |
| `LLM_ADDED`, `LLM_REMOVED`, `LLM_UNCHANGED` | the same, from the second `diff` |
| `DET_MERGED_1`, `DET_MERGED_2`, `LLM_MERGED_1`, `LLM_MERGED_2` | step 3, each run's `resolve`: the value of `nodes_merged_across_passages` |
| `KEY_FACTS` | step 5: the number after `of` on any `right relations` line |
| `DET_RIGHT_1`, `DET_RIGHT_2`, `LLM_RIGHT_1`, `LLM_RIGHT_2` | step 5, each run: `N of M` from its `right relations` line |
| `DET_PREC_1`, `DET_PREC_2`, `LLM_PREC_1`, `LLM_PREC_2` | step 5, each run: the number on its `precision` line |
| `LLM_CHANGE_1` … `LLM_CHANGE_4` | step 4, the second `diff`: its first four lines starting with `+` or `-`, from the sign to the closing `)`; write `—` for a slot with no line left (a `—` line is not shown) |
| `DL_BOTH`, `DL_DET`, `DL_LLM` | step 4b: its last line, `N added, N removed, N unchanged`: `DL_BOTH` is the `unchanged` number, `DL_DET` the `removed` number (only deterministic), `DL_LLM` the `added` number (only LLM) |
| `DL_DET_1` … `DL_DET_5` | step 4b: its first five lines starting with `-`, from the sign to the closing `)`; `—` for a slot with no line left |
| `DL_LLM_1` … `DL_LLM_5` | step 4b: its first five lines starting with `+`, the same way |
| `EDGE_LABEL` | step 6: `The edge that changed between the LLM runs, traced to its sentence (only in LLM run 1)` if you traced a `-` line; the same ending `(only in LLM run 2)` for a `+` line; `No edge changed between the LLM runs; one deterministic edge traced` for the fallback |
| `EDGE_ID` | the id you passed to `show-edge` in step 6 |
| `EDGE_GRAPH` | the graph you passed to `show-edge` in step 6, e.g. `demo-run/llm-1.json` |
| `EDGE_TRIPLE` | step 6: the text after `triple` |
| `EDGE_SENTENCE` | step 6: the text after `sentence`, with its `[[` `]]` kept, and without a trailing `(no source span)` |
| `EDGE_NOTE` | `(the LLM's quote was not found in the text)` if step 6 printed `(no source span)`; otherwise leave it empty |

When no `{{` is left in `demo-run/dashboard.html`, open it in a browser.

**8. Summarise.** In five sentences or fewer, say what the dashboard shows. Use only numbers that are on it.
