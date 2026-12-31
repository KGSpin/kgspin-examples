# Edit a bundle and see what changes

A bundle is a file intended to be driven by agentic workflows the developer builds. It holds the entity types and
relations to extract, with the settings that drive them. Editing one value by hand and looking at the output is the
quickest way to see what that value does. This page does it twice on the demo's eight passages:
1. a deterministic edit to a relation's cue;
2. an edit to the examples an agentic run shows the LLM.

Each walkthrough follows the same four steps:
1. edit the bundle's YAML;
2. compile it with the public compiler;
3. extract;
4. `diff` against the run before.

The run before is the default extract, or an agentic run of the shipped bundle.

All commands run from `kgspin-examples/extract-demo/`, with the clones side by side:

```bash
PY=$PWD/../../kgspin-core/.venv/bin/python
BP=$PWD/../../kgspin-blueprint
```

## 1. Deterministic: one relation's cue

The deep flows' relation model is given a short phrase for each relation, its `model_label`: "directed by",
"child of", "starred in" and so on. It is the relation's cue to that model. The edit below changes one of these labels:
`starred_in`'s "starred in" becomes "acted in".

**The edit:**

```bash
cp $BP/examples/twowiki.yaml /tmp/edit-label.yaml
# change the one line marked below, by hand, then:
diff -u $BP/examples/twowiki.yaml /tmp/edit-label.yaml
```

```diff
@@ -1753,7 +1753,7 @@
     confidence_floor:
       mass: 0.2
     anchors: []
-    model_label: starred in
+    model_label: acted in
     formation: {structural_token_endpoint: true, enumeration: disabled, subject_gate: disabled,
                 subject_coreference: disabled, object_typing_by_role: bound_anchor, subject_typing_by_role: disabled,
                 possessive_is_rel_marker: false, possessor_seat: none, object_seat: first_typed_after_trigger,
```

**Compile, extract, and diff against the default extract:**

```bash
(cd $BP && $PY -m scripts.compiler.compile --instance /tmp/edit-label.yaml --output /tmp/edit-label.json)
$PY demo.py extract --out graph.json                                    # the default; hash 05dc4560...
$PY demo.py extract --bundle /tmp/edit-label.json --out graph.label.json
$PY demo.py diff graph.json graph.label.json
$PY demo.py score graph.label.json
```

**Our run.** The extract printed `sha256 5eaf95ad...` and 50 relationships; the default has 55. The diff:

```text
- [3f36c002f8] gary sinyor --member_of--> london critics circle   (gary-sinyor.txt)
- [4e87d51b4d] leon the pig farmer --produced_by--> gary sinyor   (gary-sinyor.txt)
- [74a44a956e] congress --founded_by--> andrew jackson   (philip-pendleton-barbour.txt)
- [ba37d23c8f] congress --founded_by--> philip pendleton barbour   (philip-pendleton-barbour.txt)
- [58c9c6c7bd] ramesses ii --member_of--> new kingdom   (ramesses-ii.txt)
0 added, 5 removed, 50 unchanged
```

(`diff` also prints each edge's sentence; they are left out here.)

**What moved:**
- **No `starred_in` edge moved.** All seven cast edges of *Stiff Upper Lips* are still there.
- **Five edges of other relations went.** The relation model reads all the labels together, so changing one label
  changes how it scores the others.
- **Four of the five are wrong, by the gold's verdicts:** the London Critics' Circle membership (an award, not a
  membership), the two "Congress founded by" edges, and "Ramesses II member of New Kingdom" (a period).
- **One is right:** "Leon the Pig Farmer produced by Gary Sinyor" (gold fact g05).
- **`score`:** precision 0.654 → 0.702, recall 0.653 → 0.633 (gold facts recovered 32 → 31). Both are in-sample,
  and leave out the one edge `gold-exhaustive.json` has no verdict on.

**Every line of the diff is the edit's doing.** The deterministic pipelines give the same graph on every run: the
default extract printed the same hash, `05dc4560...`, each time we ran it on this branch. An agentic run
does not (section 2).

**Two edits that do nothing here, and one the compiler refuses:**
- **Removing a label is refused.** Without `model_label` on `starred_in`, the compiler stops and writes nothing: the
  relation model is given the labels only when every relation has one.
- **Adding an anchor changed no edge** on these passages, in six tries on the earlier version (not repeated on this branch): "son of" on `child_of`, "published by",
  "buried in", "headquarters are in", "shared the" and "born". A declared anchor
  is a cue for the rule-based steps, and on these eight passages it formed no edge the default did not already have.

## 2. Agentic: the examples the LLM is shown

`agentic_flash` shows the LLM each relation's definition, plus the bundle's positive and negative examples, when it
has any (see `docs/agentic-runs.md` for the key and the cost).

**The output in this section is the earlier version's** (kgspin-core `v0.3.3` or before). On this branch the edit was
checked to compile; the LLM runs were not repeated.

**The demo's bundle ships no examples,** so the edit shown here *adds* a few. Removing examples from a bundle that has
them is the same edit in reverse. The examples use names that are not in the eight passages, so the LLM cannot copy an
answer from them.

**The edit:** examples for two relations, `child_of` and `starred_in`:

```bash
cp $BP/examples/twowiki.yaml /tmp/edit-examples.yaml
# add the lines marked + below, by hand, then:
diff -u $BP/examples/twowiki.yaml /tmp/edit-examples.yaml
```

```diff
@@ -1438,6 +1438,14 @@
         lineage: bootstrap
     confidence_floor:
       mass: 0.05
+    positive_examples:
+    - subject: Charles III
+      object: Elizabeth II
+      note: a son or daughter named with a parent is that parent's child
+    negative_examples:
+    - subject: Prince Philip
+      object: Elizabeth II
+      note: a spouse is not a parent
     anchors: []
     model_label: child of
     formation: {structural_token_endpoint: true, enumeration: disabled, subject_gate: disabled,
@@ -1752,6 +1760,13 @@
         lineage: bootstrap
     confidence_floor:
       mass: 0.2
+    positive_examples:
+    - subject: Humphrey Bogart
+      object: Casablanca
+      note: an actor named in a film's cast list starred in it
+    - subject: Ingrid Bergman
+      object: Casablanca
+      note: every name in a starring list starred in the work
     anchors: []
     model_label: starred in
     formation: {structural_token_endpoint: true, enumeration: disabled, subject_gate: disabled,
```

**Compile, extract, and diff against a run of the shipped bundle:**

```bash
(cd $BP && $PY -m scripts.compiler.compile --instance /tmp/edit-examples.yaml --output /tmp/edit-examples.json)
$PY demo.py extract --flow agentic_flash --provider openrouter --model meta-llama/llama-3.3-70b-instruct \
    --upstream deepinfra/turbo --bundle /tmp/edit-examples.json --out graph.agentic-examples.json
$PY demo.py diff graph.agentic.json graph.agentic-examples.json
```

**Our run** (run 1 of the shipped bundle against the run with the examples):

```text
+ [b9120ff470] leon the pig farmer --received_award--> chaplin award   (gary-sinyor.txt)
+ [d0431a0d57] leon the pig farmer --received_award--> fipresci international critics prize   (gary-sinyor.txt)
+ [a5820237c9] pareherwenemef --child_of--> ramesses ii   (pareherwenemef.txt)
+ [67dbd38acc] philip pendleton barbour --employed_by--> united states supreme court   (sextus-barbour.txt)
- [c7d5c28fb0] gary sinyor --received_award--> chaplin award   (gary-sinyor.txt)
- [6d45477548] gary sinyor --received_award--> fipresci international critics prize   (gary-sinyor.txt)
- [876bd98b25] the unkindest cut --created_by--> gary sinyor   (gary-sinyor.txt)
- [6967327275] pareherwenemef --child_of--> pharaoh ramesses ii   (pareherwenemef.txt)
- [d31b467a91] pareherwenemef --child_of--> queen nefertari   (pareherwenemef.txt)
- [3bff70b74a] pareherwenemef --has_nationality--> egyptian   (pareherwenemef.txt)
- [562ad1b0b4] nineteenth dynasty --founded_by--> ramesses ii   (ramesses-ii.txt)
- [841945b6bb] philip pendleton barbour --born_in--> virginia   (sextus-barbour.txt)
4 added, 8 removed, 22 unchanged
```

(`diff` also prints each edge's sentence; they are left out here.)

**What moved, and what did not:**
- **`starred_in`: nothing.** Both runs returned one relation for *Stiff Upper Lips* and missed its cast list. The
  examples did not change that.
- **`child_of`:** Pareherwenemef's parent is now written "Ramesses II" rather than "Pharaoh Ramesses II", and his
  mother, Queen Nefertari, is gone. Both lost edges are facts in the gold.
- **Elsewhere:**
  - Two awards moved from Gary Sinyor to his film. The gold has them on Gary Sinyor.
  - One new edge is a gold fact: Philip Pendleton Barbour, employed by the United States Supreme Court.
  - By triple against the gold, the graph matches 16 of 49 facts. Run 1 matched 20, and run 2 of the unedited bundle
    matched 17.

**Most of this difference is not the edit.** Two runs of the *unedited* bundle already differ by about as much: 5
added, 6 removed (`docs/agentic-runs.md`, section 4). The relations the edit touched barely moved, and the other
changes are in relations it did not touch. One run before and one after cannot separate the edit's effect from
run-to-run variation. To measure an edit on an agentic pipeline, run each side several times and compare what holds
across the runs.

**Cost:** one more run of the eight passages, USD 0.006.
