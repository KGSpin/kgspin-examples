# Contributing

Thank you for your interest. Bug reports, documentation fixes and pull requests are welcome. For general questions,
write to info@kgspin.pro.

## Code of conduct

This project follows the Contributor Covenant 2.1, as kgspin-core does; see kgspin-core's
[CODE_OF_CONDUCT.md](https://github.com/kgspin/kgspin-core/blob/main/CODE_OF_CONDUCT.md). To report unacceptable
behaviour, write to **info@kgspin.pro**.

## Licence of contributions

This project is licensed under the Apache License, Version 2.0. By contributing, you agree that your contribution is
licensed under the same licence (Apache-2.0 section 5). There is **no contributor licence agreement (CLA)**.

Data you add (passages, gold facts) must be redistributable, and its source and licence go in the example's `NOTICE`.

## Developer Certificate of Origin (DCO)

Every commit must be signed off to certify the Developer Certificate of Origin 1.1
(https://developercertificate.org/). Sign off with:

```bash
git commit -s
```

which adds this line to the commit message, using your real name and an e-mail address you control:

```
Signed-off-by: Your Name <your.email@example.org>
```

Pull requests with unsigned commits cannot be merged. To sign off commits you already made:
`git rebase --signoff <base>`, then force-push your branch.

## Setting up

The examples run kgspin-core and kgspin-blueprint from clones that sit next to this one. kgspin-core's `uv sync`
installs kgspin-errors and kgspin-interface from their public repositories at the tags pinned in its
`pyproject.toml`, not from the clones beside it; clone those two to read or change them (install a changed one into
kgspin-core's environment with `uv pip install -e ../kgspin-interface`). kgspin-loom is used only by
`extract-demo/`'s optional resolve step and its `PROMPT.md`. Each example's `README.md` gives the exact commands;
for `extract-demo/`:

```bash
git clone --branch v0.1.1 https://github.com/kgspin/kgspin-errors.git
git clone --branch v0.59.1 https://github.com/kgspin/kgspin-interface.git
git clone --branch v0.3.3 https://github.com/kgspin/kgspin-core.git
git clone --branch v0.2.2 https://github.com/kgspin/kgspin-blueprint.git
git clone --branch v0.1.1 https://github.com/kgspin/kgspin-loom.git
git clone https://github.com/kgspin/kgspin-examples.git
cd kgspin-core && uv sync --extra dev && cd ..   # --extra dev adds pytest to kgspin-core's environment
```

These are the clones of `extract-demo/README.md`, "The default demo by hand"; `--extra dev` is added for the tests.

## Running the tests

From this repository's root, with kgspin-core's environment (`uv sync --extra dev` above installs pytest in it):

```bash
../kgspin-core/.venv/bin/python -m pytest extract-demo/test_demo.py
```

The test runs the extraction, which loads models; the first run downloads their weights (see `NOTICE`), so it needs
network access once.

All kept tests must pass before a pull request is merged. If you change behaviour, add or update a test.

## Pull requests

- Keep each pull request to one change, with a short description of what and why.
- Do not commit credentials, personal data, model weights, or data you do not have the right to redistribute.

## Reporting security issues

Do not open a public issue. Follow [SECURITY.md](SECURITY.md).
