# Agentic runs

`extract --flow agentic_flash` asks an LLM to read the passages instead of the demo's deterministic pipelines (see
`docs/choosing-a-pipeline.md`). The engine still does the rest:
- it keeps only the bundle's entity types and relations;
- it checks each relation's quoted sentence against the text;
- it resolves the passage's subject and words such as "he" or "the company";
- it writes the same graph format, so `score`, `diff`, `compare` and `show-edge` work as before.

**Which version the numbers are from.** Every agentic run on this page was made with the earlier version (kgspin-core
`v0.3.3` or before). We did not repeat them on this branch; the costs, times and graphs are a guide only. The
`graph.saved.json` they are set beside in section 5 is the earlier one too.

**Before you start:**
- **It costs money on a hosted model,** a little per passage (the table below). Check your provider's prices and set a
  spending limit on your account.
- **Your text goes to the provider.** Do not send confidential documents to a hosted model.
- **Two runs differ.** The same passages, model and settings give a different graph from one run to the next. The
  deterministic pipelines do not.
- **Running against a local model is coming soon.**

## 1. Choose a provider and set its key

The engine calls one of three providers. Install the provider's client package into kgspin-core's environment once,
and set the provider's key in your shell:

| Provider | `--provider` | Install, in kgspin-core | Key |
|---|---|---|---|
| OpenRouter (many hosted models behind one key) | `openrouter` | `uv sync --extra openai` | `OPENROUTER_API_KEY` |
| Google Gemini | `gemini` | `uv sync --extra gemini` | `GEMINI_API_KEY` (or `GOOGLE_GENAI_API_KEY`) |
| Anthropic | `anthropic` | `uv sync --extra anthropic` | `ANTHROPIC_API_KEY` |

```bash
export OPENROUTER_API_KEY=...        # your own key; never commit it or paste it into a file in a repository
```

- **The key is read from the environment.** `demo.py` and the engine never print or store it.
- **Name the provider and the model on every run,** with `--provider` and `--model`. The engine picks neither: a key that is
  set chooses nothing. (The earlier version used the first provider whose key was set.)
- **If the provider, the model, the client package or the key is missing,** `extract` stops before any call and says which one.

## 2. Run it

```bash
$PY demo.py extract --flow agentic_flash --provider openrouter \
    --model meta-llama/llama-3.3-70b-instruct --upstream deepinfra/turbo --out graph.agentic.json
$PY demo.py compare graph.saved.json graph.agentic.json
$PY demo.py score graph.agentic.json
$PY demo.py show-edge <an edge id from graph.agentic.json> graph.agentic.json
```

- **`--model`** is the provider's model id. It is required, as `--provider` is.
- **`--upstream`** (OpenRouter only) pins the host that serves the model. Without it, OpenRouter may route each call to
  a different host, and the engine records the run as not reproducible. With it, every call goes to that host, or the
  call fails.
- **`--passages`, `--bundle` and `--genre`** work as with the deterministic pipelines.
- **`agentic_analyst`** runs the same way, with two calls per window and no quoted evidence.

## 3. What it costs and how long it takes

Our runs, on one cheap hosted model (Llama 3.3 70B Instruct, pinned to one host through OpenRouter):

| Text | LLM calls | Tokens in / out | Cost (USD) | Wall time |
|---|---|---|---|---|
| This demo's eight passages | 8 | 18,800 / 14,000 | 0.006 | 9 minutes (one call per passage, one after another) |
| One 10-K, whole (Workday; 365,000 characters) | 32 | 176,000 / 43,000 | 0.03 | about 30 minutes |
| Eight whole 10-Ks (the sample answer key's filings) | 372 | 2.07 million / 0.56 million | 0.39 | several hours, one filing after another |

- **One call per window of about 12,000 characters,** so a short passage is one call. A long document is one call per
  window, run one after another.
- **Prices differ by model and host,** and change. Multiply the token counts by your model's prices.
- **A slow call can take minutes;** the engine waits for it. Our two runs of the eight passages took 9 minutes each; a
  third, on a busier hour, needed more than 15.
- **A call can fail** (for example, a reply that is not valid JSON). The engine then has nothing for that window, and
  that passage's graph is missing its edges: run it again.

## 4. Two runs differ: see it

```bash
$PY demo.py extract --flow agentic_flash --provider openrouter --model meta-llama/llama-3.3-70b-instruct \
    --upstream deepinfra/turbo --out graph.agentic-2.json
$PY demo.py compare graph.agentic.json graph.agentic-2.json
```

```text
graph.agentic.json sha256 9e400239f4dadd91a0129a3619061dd0c5300e40fcf19dd628577a49b54c10c9
graph.agentic-2.json sha256 bb1007b214e8147ce849cd09a72f0ba8a3350007f1ded7b4df54bcfc1883d14a
DIFFERENT:
+ [3bab7a8302] lucasarts --based_in--> san francisco california   (lucasarts.txt)
+ [98bb53cd6a] the walt disney company --based_in--> san francisco california   (lucasarts.txt)
+ [68dacac592] pareherwenemef --child_of--> nefertari   (pareherwenemef.txt)
+ [b50036dc3c] pareherwenemef --child_of--> ramesses ii   (pareherwenemef.txt)
+ [6e725f25ce] philip pendleton barbour --died_in--> united states   (philip-pendleton-barbour.txt)
- [87d57a36be] lucasarts --based_in--> san francisco   (lucasarts.txt)
...
5 added, 6 removed, 24 unchanged
```

The deterministic default, run twice, prints `IDENTICAL`:

```bash
$PY demo.py extract --out graph.json
$PY demo.py compare graph.saved.json graph.json
```

## 5. What our runs found, beside the default

All three graphs below are scored by the same rule: a triple match against the 49 gold facts.

| Graph | Edges | Edges with a source span | Gold facts matched | Precision by triple | Recall by triple |
|---|---|---|---|---|---|
| The deterministic default (`graph.saved.json`) | 54 | 54 | 30 | 0.556 | 0.612 |
| `agentic_flash`, run 1 | 30 | 28 | 20 | 0.667 | 0.408 |
| `agentic_flash`, run 2 (same inputs) | 29 | 28 | 17 | 0.586 | 0.347 |

- **The two pipelines return different edges.** In both of our runs, the agentic flow returned one relation for
  *Stiff Upper Lips*, so it missed the film's cast list, which the default finds. Run 1 found "LucasArts based in San
  Francisco" and "Ramesses II buried in the Valley of the Kings", which the default misses.
- **These are in-sample scores on eight passages** from one model on one day. They are not a comparison of the two
  approaches in general.

## 6. Reading the graph

- **`score`**: an agentic graph's edges have no verdict in `gold-exhaustive.json`, which judged the saved graph's
  edges. So `score` adds rows matched by triple against the 49 gold facts. By triple, a true edge the facts do not
  list counts against precision.
- **`show-edge`**: an edge whose quote the engine found in the text shows the sentence with the span marked. An edge
  whose quote it could not find is kept, and shows "(no source span)".
- **The graph records what was asked:** provider, model and upstream, under `llm_request`. That record is not part of
  the graph's hash.
