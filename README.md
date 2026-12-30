# kgspin-examples

Runnable examples for [kgspin-core](https://github.com/kgspin/kgspin-core), the KGSpin extraction engine, and [kgspin-blueprint](https://github.com/kgspin/kgspin-blueprint), its schemas, flows and example bundles.

**This is the `experimental` branch.** It runs on the `experimental` branches of kgspin-core and kgspin-blueprint (bundle
schema 6.3.55, compiled bundle format 5). The earlier version, the one in the demo video, runs on kgspin-core `v0.3.3`
and kgspin-blueprint `v0.2.2`: see
[Running the earlier version](extract-demo/README.md#running-the-earlier-version).

It holds one demo, [`extract-demo/`](extract-demo/): a knowledge graph from eight Wikipedia passages, with no LLM, on CPU. The same demo can also run an LLM pipeline on
the same passages ([`extract-demo/docs/agentic-runs.md`](extract-demo/docs/agentic-runs.md)) and score any graph against an answer key.

The fastest way in is [`extract-demo/PROMPT.md`](extract-demo/PROMPT.md): give it to a coding agent that can run
commands in a terminal, and it installs everything and runs two passages through KGSpin deterministic twice and
KGSpin agentic twice (the agentic runs need an LLM provider key). The
[demo video (2 min 13 s)](extract-demo/README.md#demo-2-min-13-s), which plays at the top of the demo's README,
shows one such run: the same graph from both deterministic runs, a different graph from each agentic run.

The demo runs from clones that sit side by side, as its README describes. To use KGSpin in your own code, install
the `kgspin` package, which brings in the engine and the bundles (`pip install kgspin`); install a single kgspin-*
package only when you need just that part.

This project is built with AI-assisted development, using an
[agentic workflow template](https://github.com/apireno/agent-workflow-template).
