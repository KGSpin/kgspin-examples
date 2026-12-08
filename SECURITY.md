# Security policy

## Reporting a vulnerability

Please report security issues privately to **security@kgspin.pro**. Do not open a public
issue, pull request or discussion for a suspected vulnerability.

Include, where you can:
- the affected repository and the commit hash or tag;
- what the issue is and what an attacker could do with it;
- steps to reproduce, or a proof of concept;
- whether you believe it is already public.

What happens next:
1. We acknowledge your report.
2. We confirm or rule out the issue and tell you which.
3. If confirmed, we prepare a fix, agree a disclosure date with you, and credit you in the release notes unless you
   ask us not to.

Please give us a reasonable chance to fix the issue before you disclose it.

## Supported versions

kgspin-examples is distributed as source from git. It is **not published on PyPI**. Security fixes are made on the
latest commit of `main` only.

The examples run [kgspin-core](https://github.com/kgspin/kgspin-core) and the bundles of
[kgspin-blueprint](https://github.com/kgspin/kgspin-blueprint) from their own clones. An issue in either of those
belongs to that repository; report it to the same address, and its own `SECURITY.md` says which versions are
supported.

## Trust boundary: model weights

The examples run kgspin-core, which **downloads model weights at run time from third-party endpoints** (Hugging Face
and the spaCy model releases) the first time a model is used, when you pass `--allow-model-download`. Those weights
are not part of this repository and are not reviewed by this project. Loading a model runs third-party files on your
machine, so treat every model source as a trust boundary:

- download models only from sources you trust;
- in restricted environments, pre-download the weights, review them, and run with network access to model hosts
  disabled;
- the models kgspin-core loads, with their source endpoints and licences, are listed in kgspin-core's `NOTICE`, and
  its `SECURITY.md` describes the known limitations of how they are fetched.

## Scope

In scope: the code and data in this repository on `main`. Out of scope: kgspin-core and kgspin-blueprint (see
"Supported versions"), third-party models and data, and vulnerabilities in dependencies that are already reported
upstream (report those upstream; tell us if a version we use is affected).
