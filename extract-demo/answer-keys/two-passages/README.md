# Answer key for the two passages PROMPT.md runs

The true facts that `passages/gary-sinyor.txt` and `passages/stiff-upper-lips.txt` state within the demo bundle's
relations: 23 facts, in the format of `../../docs/answer-key-format.md`, so that `demo.py score --gold` scores a
deterministic graph and an LLM graph of these two passages by the same rule.

They are the 23 gold facts of these two passages in `../../gold-exhaustive.json` (see `../../gold-exhaustive-NOTE.md`),
copied unchanged, one key entry for the pair. Each fact's sentence is in `evidence.json`. The files were written,
from `extract-demo/`, with:

```bash
python3 -c 'import json; g=json.load(open("gold-exhaustive.json")); P=("gary-sinyor.txt","stiff-upper-lips.txt"); F=[f for f in g["gold"] if f["passage"] in P]; json.dump({"gary-sinyor+stiff-upper-lips":[{"subject":f["subject"],"subject_aliases":[],"predicate":f["predicate"],"object":f["object"],"object_aliases":[],"evidence_id":f["id"]} for f in F]},open("answer-keys/two-passages/answer-key.json","w"),indent=1,ensure_ascii=False); json.dump({f["id"]:{"kind":"sentence","text":f["sentence"]} for f in F},open("answer-keys/two-passages/evidence.json","w"),indent=1,ensure_ascii=False)'
```

**Scores against it are in-sample:** the passages are from the 2WikiMultihopQA training split.
