# extract-demo exhaustive gold: how it was made

**Which graph it judges.** The verdicts below are for the earlier version's graph (54 edges, hash `c50e25e2…`, kgspin-core
`v0.3.3`). `graph.saved.json` and `graph.edited.json` on this branch are the experimental engine's. The gold facts and
the verdicts already given are unchanged. Of the new graph's 55 edges:
- **51 carry a verdict by edge id.**
- **2 keep the verdict of the same fact under another name.** The experimental graph names the passage's subject "dr sextus
  barbour", where the earlier one had "sextus barbour". The predicate, the object and the sentence are the same, and by the
  rules below an alias counts as the same entity. `7b539dbede` (`member_of` the Barbour political family, true, g49) takes
  the verdict of `96c0a1c438`; `d8334901c5` (`employed_by` the Supreme Court, false) takes that of `cc5de4e14a`. Both are
  listed near the end of `edges`, marked `experimental graph only`, with the edge they come from in `verdict_from`. The
  `counts` in the file, and those below, are still of the earlier graph.
- **1 is new and was judged by an AI reader,** by the rules below; no person has checked it. `815bccd40b`, *Ramesses II*
  `buried_in` Beit el-Wali, is false with the reason "unstated": its sentence says only that inscriptions there commemorate
  his expeditions, and the passage says he was buried in the Valley of the Kings (g32). It is listed last in `edges`, marked
  `experimental graph only`.
- **1 has no verdict:** `lucasarts entertainment company llc has_nationality american` (`80ce06e195`). The gold holds the fact
  (g16), but no edge stating it was ever judged. `score` says so and adds its rows by triple.

**What it is:** an exhaustive gold for the 8 demo passages in `passages/`, plus a verdict on each of the 54 edges that
`demo.py extract` produces from them. The edges come from the bundle `examples/twowiki-sr.compiled.json`
(sha256 `5e9724e4…afbe`), with kgspin-blueprint's `discovery_deep` and `fan_out_deep` flows (`references/flows/`)
merged, 54 entities; their ids are those in that version's `graph.saved.json`. File: `gold-exhaustive.json`.

## Who wrote it, and who checked it
- **Written by an AI reader,** on 2026-12-02, under the rules below. The reader had the extracted edges in view while
  it wrote the gold facts, so the gold is not blind to the output. 17 of the gold facts have no true edge.
- **Regenerated 2026-12-03** when the demo moved to blueprint's flows (the ones the 2Wiki benchmark ran):
  - the gold facts and the ambiguous list were unchanged, and the verdicts on the 42 edges both graphs share were
    carried over by edge id;
  - the 12 new edges were judged by a second AI reader, by the same rules. A third AI reader's provisional verdicts
    were in view, so that read was not independent; the two agreed on all 12. The new edges are mostly the surname
    edges ("Barbour", "Sinyor") now resolved to the passage's subject: 8 true, 3 false and 1 ambiguous, and one more
    gold fact (*The Unkindest Cut* `created_by` Gary Sinyor) is recovered;
  - the same second reader judged the one edge that occurs only in `graph.edited.json` (the bundle without "he"):
    *Philip Pendleton Barbour* `member_of` Congress, read from "Barbour returned to Congress in 1827…". It is true
    (g29) and is listed after the 54 in `edges`, marked `graph.edited.json only`, so `score graph.edited.json` judges every
    edge.
- **Checked by a person,** on 2026-12-06: 23 of the 54 edges and 3 of the gold facts the demo did not find (listed in
  `person_check` in the JSON). The 23 are the walk-through edge, the six edges the "he" edit touches, the nine the AI
  reader found hardest, and seven picked at random.
  - The person agreed with 21 of the 23 edge verdicts and with all 3 gold facts.
  - The person changed 2 verdicts from ambiguous to true, and each is now a gold fact: *Lucasfilm* `founded_by`
    George Lucas ("founded … by George Lucas as Lucasfilm Games, … his film company, Lucasfilm": g48), and
    *Sextus Barbour* `member_of` Barbour political family ("a scion of the Barbour political family": g49; the graph
    types the family as an organisation).
  - The other 31 edges, and the other gold facts, were not checked by a person.
- **In-sample:** these are 2WikiMultihopQA TRAINING passages, the same split the bundle was tuned on. Precision and
  recall here are an on-screen illustration, not a benchmark result.

## The rules
- **Facts from the passage only:** a fact is gold only if the passage states it, not from world knowledge.
- **Schema:** the bundle's **26** relationship predicates, with each predicate's definition and seat types. The
  extracted graph uses 13 of them.
- **Surfaces:** each entity is written in full as the text names it (the title for the passage's subject).
  - A fact that two predicates both express truthfully is listed once under each.
  - For example, an Associate Justice is listed under both `member_of` and `employed_by` for the Supreme Court.
- **Edge verdicts:** each edge is judged from its own evidence sentence, with a one-word reason for each false edge.
  - An edge whose fact is true elsewhere in the passage, but not in its sentence, is false with the reason
    "evidence". Examples: "LucasArts founded_by Lucas" from the 1990 reorganisation sentence; "Ramesses II
    has_nationality Egyptian" from "Egyptian control over Canaan".
  - Surname or alias surfaces ("Sinyor", "Barbour", "Lucasfilm Games", "the Court") count as the same entity.
- **Matching an edge to a gold fact:** by passage, predicate, and the normalised subject and object, through an
  explicit alias list. Every true edge matches a gold fact.

## Counts

| | |
|---|---:|
| Gold facts | **49** (Gary Sinyor 15, Philip Pendleton Barbour 8, Stiff Upper Lips 8, LucasArts 6, Ramesses II 4, Sextus Barbour 5, Pareherwenemef 2, The Adventurer 1) |
| Ambiguous, kept OUT of gold (listed with reasons) | 8 |
| Edges judged | 54: **35 true, 17 false, 2 ambiguous** |
| Precision (true / (true + false)) | **0.673** |
| Gold facts recovered by a true edge | 32 of 49, recall **0.653** |

**False edges, by reason:**

| reason | edges |
|---|---:|
| evidence | 4 |
| unstated | 3 |
| period | 2 |
| successor | 2 |
| nonsense | 2 |
| award | 1 |
| mother | 1 |
| unrelated | 1 |
| subject | 1 |

**Ambiguous edges:**
- "Arts Theatre based_in London": a venue, not an organisation.
- "George Lucas employed_by Lucasfilm" ("his film company"): ownership, not employment.

## Judgement calls
1. **The sampled `gold.json` says James Barbour `sibling_of` Philip Pendleton Barbour.** The passage only says
   "members of Barbour's family, including Governor James Barbour". The exhaustive gold leaves it out, as not stated
   by this text.
2. **Nationality from a birthplace or a reign** ("born Manchester, England"; "ruled Egypt"):
   - kept for Ramesses II ("ruled Egypt", "pharaoh … of Egypt");
   - left out for Gary Sinyor, whose birthplace is stated but whose nationality is not.
3. **True but not expressible:** "Pi-Ramesses founded_by Ramesses II". A city is typed GPE, and `founded_by` takes an
   ORG.
4. **Changed by the person's check:** "Lucasfilm founded_by George Lucas" and "Sextus Barbour member_of Barbour
   political family" were ambiguous in the AI read and are true (see above).
