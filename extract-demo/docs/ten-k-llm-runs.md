# Two LLM pipelines on 10-K filings, with one cheap model

This page runs two LLM pipelines on the sample answer key's filings and scores each graph against the key:

- **KGSpin agentic** (`agentic_flash`): an LLM reads each window of a filing and returns entities and relations
  under the finance bundle's schema; the engine checks each quoted sentence against the text and admits the rest.
- **HippoRAG 2**: HippoRAG's own extraction step (OpenIE, version 2.0.0a4), which writes free-text triples, then a
  fixed map of 85 phrases (`answer-keys/predicate-map.json`) that conforms its predicates to the bundle's six
  relations, so the same key can score it.

Both call the same model on OpenRouter. The default is a cheap model, `meta-llama/llama-3.1-8b-instruct`, pinned
to one provider endpoint (`deepinfra/fp8`, fp8), at temperature 0. Any OpenRouter chat model can be named instead,
but check its HippoRAG 2 replies first (below): HippoRAG's parse reads only a `{"triples": [...]}` object.

**Which version the numbers are from.** Every run on this page was made with the earlier version of the engine and bundle.
We did not repeat them on this branch, so expect other KGSpin agentic counts. HippoRAG 2's step uses neither.

**Caveats:**
- **An LLM's graph varies by run**, even at temperature 0. One run is one sample: expect a different count each
  time.
- **Scores against this key are in-sample for KGSpin agentic.** The finance bundle's prompt examples were drawn from
  these filings, and the bundle was fitted on them.
- **The map is ours, written once.**
  - It came from the six relation definitions in the finance bundle alone, before any scoring. No answer-key fact
    and no extraction output was consulted.
  - HippoRAG 2 has no schema of its own; the map is the step that lets this key score it, and the score depends on
    it. A different map gives a different score. Scored under its own predicate strings, our HippoRAG 2 run below
    finds 27 of the 496 facts; with the map, 123.
- **Your text of a filing will not be byte-for-byte ours.** We have not measured how much that moves the count.
- **Matching rule:** a fact counts when an edge has the same relation and both names match after case and accent
  folding (trademark signs dropped), in either direction.

## 1. Set up

From the setup in `README.md` (kgspin-core, kgspin-blueprint and kgspin-examples cloned side by side):

```bash
cd kgspin-core && uv sync --extra openai && cd ..          # the agentic flow's OpenAI-compatible client
cd kgspin-examples/extract-demo
PY=$PWD/../../kgspin-core/.venv/bin/python

# HippoRAG 2's prompts, without its retrieval stack (torch, vllm): a small separate environment
uv venv .venv-hipporag
VIRTUAL_ENV=$PWD/.venv-hipporag uv pip install openai tenacity
VIRTUAL_ENV=$PWD/.venv-hipporag uv pip install --no-deps hipporag==2.0.0a4
HR=$PWD/.venv-hipporag/bin/python

cp .env.example .env     # then put your OpenRouter key in .env
```

`.env` holds `OPENROUTER_API_KEY`, and optionally `KGSPIN_TENK_MODEL` and `KGSPIN_TENK_UPSTREAM`. It is ignored by
git. Set a spending limit on the key at OpenRouter.

## 2. The filings

Fetch the eight filings listed in `answer-keys/README.md` from EDGAR and save each one's main document as text, as
`docs/bring-your-own-documents.md` describes. Put each in a folder named by its ticker, with its `protagonists.json`:

```text
~/my-docs/tenk/
  BC/brunswick-10k.txt        BC/protagonists.json
  INTC/intel-10k.txt          INTC/protagonists.json
  ...
  WDAY/workday-10k.txt        WDAY/protagonists.json
```

```json
{"workday-10k.txt": {"main_entity": "WORKDAY, INC.", "aliases": []}}
```

Name the filer as its cover page does. Our runs used: BC "Brunswick Corporation", INTC "INTEL CORPORATION", BWA
"BorgWarner Inc.", FENC "FENNEC PHARMACEUTICALS INC.", WDAY "WORKDAY, INC.", AXON "Axon Enterprise, Inc.", ARES
"ARES MANAGEMENT CORPORATION", APGE "Apogee Therapeutics, Inc.". HippoRAG 2 also uses the name in each chunk's title.

## 3. A short run first

Run one filing first, your longest (ARES), with a spending cap, to see the cost before you run all eight:

```bash
$HR tenk_llm.py hipporag --filings ~/my-docs/tenk --only ARES --max-usd 1
$PY tenk_llm.py agentic  --filings ~/my-docs/tenk --only ARES --max-usd 1
```

Each prints a header (model, endpoint, list price, temperature), then one line per filing with its calls, tokens,
USD spent and edges, then the score.
The USD is what OpenRouter reports for your key, before and after.
`--max-usd` starts no new filing (and, for HippoRAG 2, no new retry pass) once that much is spent.

## 4. All eight

```bash
$HR tenk_llm.py hipporag --filings ~/my-docs/tenk --max-usd 5
$PY tenk_llm.py agentic  --filings ~/my-docs/tenk --max-usd 5
$PY tenk_llm.py score    --filings ~/my-docs/tenk
```

- **The graphs** go to `tenk-hipporag/` and `tenk-agentic/`, one `<TICKER>.json` per filing, in `demo.py`'s graph format. So these work on any of them:
  - `$PY demo.py score tenk-agentic/WDAY.json --gold answer-keys/answer-key.json --filing WDAY`;
  - `demo.py diff`;
  - `demo.py show-edge` (agentic edges carry their sentence and span; a HippoRAG 2 edge carries its chunk).
- **HippoRAG 2's raw triples** are kept in `tenk-hipporag/save/`.
- **Each run's record** (settings, per-filing tokens and USD, the score) is in `run-<time>.json`.
- **Another model:** `--model <openrouter id> --upstream <endpoint tag>`. The endpoint tags are listed on the model's
  OpenRouter page.

## What `hipporag` does, exactly

- **Chunks:** HippoRAG 2.0.0a4 ships no chunker, so the text is packed into chunks of at most 2,000 characters at sentence
  boundaries (split at `.`, `!` or `?` followed by a space, and at line breaks; no overlap). Each chunk is sent as
  `"{main_entity} Form 10-K fiscal year {year}\n{chunk}"`, as HippoRAG's `main.py` sends a passage with its title.
- **Calls:** two per chunk: HippoRAG's NER prompt, then its triple prompt given those entities. The prompts are HippoRAG's
  own, read from the installed package. Settings as HippoRAG's client sends them: temperature 0, one choice, no token cap.
  Four chunks at a time. A failed call is retried in a later pass, up to 4 passes.
- **Parse:** HippoRAG's own regular expressions, JSON repair and triple filter, with one change: `ast.literal_eval`
  in place of its `eval` of the model's reply, so a reply cannot run code. Our earlier Llama 3.3 70B run made the
  same change.
- **Conform:** a triple whose predicate the map names becomes an edge of that relation (subject and object swapped
  for an inverse phrase such as "acquired by"). Other triples are dropped. The map's normalisation is in the file.

## Choosing another model

HippoRAG 2.0.0a4 reads the triple step's reply only if it contains a `{"triples": [...]}` object. A reply in
another shape, such as a bare list of triples, gives no triples, and HippoRAG does not mark the chunk as failed. We
saw this with `mistralai/mistral-nemo`: on the longest filing (ARES), 11 of its 508 chunks yielded triples. So run
the short run first and look at the `hipporag` line: a run whose edges are near 0 is a format failure, not a
result. `tenk-hipporag/save/<TICKER>.openie.json` holds each chunk's entities and triples.

## Our runs

*2026-12-12:* `demo.py` now drops trademark signs (™ ® ℠ © ℗) from names before it folds them. Every graph on this
page was rebuilt and scored again with it, including the earlier larger-model runs below; no count changed.

One run each, December 2026, on the eight filings of the answer key: `meta-llama/llama-3.1-8b-instruct`,
endpoint `deepinfra/fp8` (DeepInfra, fp8), USD 0.02 / 0.04 per million input / output tokens, temperature 0.
**One run; varies by run.** Facts found under the right relation (`demo.py score --gold`), of 496:

| Filing | Facts | KGSpin agentic | HippoRAG 2 + map |
|---|---|---|---|
| BC | 22 | 3 | 2 |
| INTC | 100 | 5 | 27 |
| BWA | 26 | 3 | 10 |
| FENC | 19 | 0 | 3 |
| WDAY | 60 | 5 | 13 |
| AXON | 167 | 5 | 41 |
| ARES | 37 | 6 | 12 |
| APGE | 65 | 4 | 15 |
| **Total** | **496** | **31** | **123** |

**Cost**, from each call's tokens × the list price above, for the eight filings:
- HippoRAG 2: USD 0.26.
- KGSpin agentic: USD 0.25.

**Calls.**
- HippoRAG 2 made two calls per 2,000-character chunk (4,358 calls).
- KGSpin agentic made one call per window (366 calls).

**Time.** Run one filing at a time, KGSpin agentic took 1.7 to 3.2 hours a filing. Llama 3.1 8B writes long replies,
about 13,000 output tokens a call. HippoRAG 2 took 14 to 41 minutes a filing.

**Against an earlier run on a larger model.**
- **Earlier run:** one run each with Llama 3.3 70B (DeepInfra, fp8). KGSpin agentic found 166 of these 496 facts;
  HippoRAG 2 found 186.
- **More than the model changed.**
  - That KGSpin agentic run used a copy of the bundle whose prompt examples come from other companies.
  - The bundle in this repository carries examples drawn from these filings. That should, if anything, help the run
    here, so the example change does not account for the lower count.
  - Llama 3.1 and 3.3 also differ in more than size. These runs do not show what caused the difference, or how it
    divides between model and examples.
- **How the model was picked:** the cheapest model whose replies HippoRAG 2's parse reads. Nothing checked KGSpin
  agentic's parse first.
- **Agentic parse failures:** with this model, 40 of KGSpin agentic's 366 windows returned JSON that did not parse.
  The engine logs each one (`agentic JSON fallback parse failed`, in the run's `runner.log`) and scores the window as
  empty.

**In practice:** on this run, the cheap model gave HippoRAG 2 a usable graph and gave KGSpin agentic a sparse one. To
try KGSpin agentic on your own filings, start with a larger model. That is advice from one run, not a measured effect
of model size.
