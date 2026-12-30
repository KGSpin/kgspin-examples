# Choosing a pipeline

`extract` runs one of eight pipelines ("flows"), chosen with `--flow`. With no `--flow`, it runs the default: the two
deep flows, `discovery_deep` and `fan_out_deep`, merged per passage. This is the graph the rest of this demo shows,
and it gives the same hash on every run.

| Flow | `--flow` | How it works | What it needs | Same graph every run? |
|---|---|---|---|---|
| **The default** | (none), or `both` | `discovery_deep` and `fan_out_deep`, run in parallel and merged per passage | Models from the first run's download (`--allow-model-download`); CPU only | yes |
| Discovery, deep | `discovery_deep` | Entities first, found by GLiNER, then the relations between them, with a relation model | as the default | yes |
| Fan-out, deep | `fan_out_deep` | Relation cues first, then the names around them, with the relation model | as the default | yes |
| Discovery, balanced | `discovery_balanced` | Entities first, found by spaCy, with full rule-based evidence | its models, downloaded on the first run; CPU only | yes |
| Fan-out, balanced | `fan_out_balanced` | Relation cues first; the default pipeline of the SEC-filing document type | its models, downloaded on the first run; CPU only | yes |
| Discovery, rapid | `discovery_rapid` | Entities first, found by spaCy, with lexical evidence only; the fastest | its models, downloaded on the first run; CPU only | yes |
| Fan-out, rapid | `fan_out_rapid` | Relation cues first, with spaCy as its only model evidence; fast | its models, downloaded on the first run; CPU only | yes |
| **Agentic, flash** | `agentic_flash` | An LLM reads each window of text and returns typed entities and relations, each with a quoted sentence. The engine checks every quote against the text, keeps only the bundle's types and relations, and admits the rest. | An LLM provider: its key and its client package (`docs/agentic-runs.md`). Costs money on a hosted model. | **no** |
| Agentic, analyst | `agentic_analyst` | Two LLM calls per window: entities, then relations. It asks for no quoted evidence, so no edge has a checked source sentence. | as `agentic_flash`, at about twice the calls | **no** |

## When to pick which

- **Start with the default.** It is the pipeline this demo's score and saved graph come from. It needs no key and no
  network once the models are downloaded, and the same input gives the same graph.
- **Pick one deep flow alone** to see what each one contributes to the merged graph. `diff` the single-flow graph
  against the default one.
- **Pick a rapid or balanced flow for speed, with a bundle that declares cues.** They load fewer or smaller models. On this
  demo's own bundle all four give an empty graph, as they did on the earlier version: these flows have no relation model,
  and none of the bundle's relationships has an anchor, so nothing proposes an edge.
- **Pick `agentic_flash` to see what an LLM finds in the same text.** Compare its graph with the default one: `compare`
  says DIFFERENT and lists the edges that differ.
  - It reads the bundle's definitions, and its examples if the bundle has any.
  - It quotes a sentence for every relation, and the engine checks each quote against the text.
  - Expect a different graph on each run, even with the same model (`docs/agentic-runs.md`).
- **`agentic_analyst` is for comparison only.** Its edges carry no checked evidence, so `show-edge` shows no source
  span for them.

## What stays the same across pipelines

**Every pipeline reads the same inputs:** the same bundle (`--bundle`), document type (`--genre`) and passages folder
(`--passages`). A bundle defines the entity types and relations to extract. It is a file intended to be driven by
agentic workflows the developer builds.

**Every pipeline writes the same graph format**, so `score`, `diff`, `compare` and `show-edge` work on any of them:
- **`score`** checks each edge against the gold. An edge of the saved graph has a verdict in `gold-exhaustive.json`;
  an edge of another pipeline's graph usually has none. For such a graph, `score` adds a second set of rows, matched
  by triple against the 49 gold facts.
- **`diff`** and **`compare`** list the edges that differ between two graphs.
- **`show-edge`** shows an edge's source sentence, when the pipeline recorded one.
