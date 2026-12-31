"""extract-demo: two extractions of the same passages give the same graph hash.

    python -m pytest extract-demo/test_demo.py      # from kgspin-examples, with kgspin-core's interpreter;
                                                                  # needs the models in the local cache
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1] / "kgspin-core"
BLUEPRINT = HERE.parents[1] / "kgspin-blueprint"


def _sha(out: Path) -> str:
    r = subprocess.run([sys.executable, str(HERE / "demo.py"), "extract", "--out", str(out)],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    line = next(x for x in r.stdout.splitlines() if x.startswith("sha256"))
    return line.split()[1]


def test_resolve_exact_same_type_keeps_raw():
    """resolve on a two-passage graph: an exact, same-typed match is canonical; a different type is not."""
    pytest.importorskip("kgspin_loom")
    sys.path.insert(0, str(HERE))
    import demo
    ent = lambda p, s, t: {"passage": p, "name": demo.norm(s), "surface": s, "types": t, "flows": ["x"]}
    g = {"format": demo.GRAPH_FORMAT, "passages": [{"name": "a.txt"}, {"name": "b.txt"}],
         "entities": [ent("a.txt", "Ann Lee", ["INDIVIDUAL_PERSON"]), ent("b.txt", "ann  lee", ["INDIVIDUAL_PERSON"]),
                      ent("c.txt", "Ann Lee", ["ORG"])],
         "edges": [{"id": "e", "passage": "b.txt", "subject": "ann lee", "predicate": "p", "object": "ann lee"}]}
    feed = {"format": demo.RECORDS_FORMAT, "records": [{"id": "r1", "type": "INDIVIDUAL_PERSON", "name": "Ann Lee",
                                                     "aliases": []}]}
    c = demo.resolve(g, feed)
    m = [e["canonical"] and e["canonical"]["id"] for e in c["entities"]]
    assert m == ["r1", "r1", None]
    assert [e["raw"] for e in c["entities"]] == ["Ann Lee", "ann  lee", "Ann Lee"]
    assert demo.resolve_stats(c)["nodes_merged_across_passages"] == 1


@pytest.mark.skipif(not (CORE / "scripts/spec/run_extract.py").is_file()
                    or not (BLUEPRINT / "examples/twowiki.compiled.json").is_file(),
                    reason="needs kgspin-core and kgspin-blueprint next to kgspin-examples")
def test_extract_twice_same_hash(tmp_path):
    assert _sha(tmp_path / "a.json") == _sha(tmp_path / "b.json")


def test_extract_takes_genre_and_passages_folder(tmp_path, monkeypatch, capsys):
    """--genre and --passages reach the runner's inputs, protagonists.json is read from the given folder, and show-edge
    --passages reads the edge's passage from it. No model:
    core's subject pre-check is stubbed and the run stops before any runner process starts."""
    sys.path.insert(0, str(HERE))
    import demo

    core, bp = tmp_path / "core", tmp_path / "bp"
    for f in (core / demo.RUNNER, bp / "b.json", bp / "g.yaml",
              *(bp / demo.FLOW_DIR / f"{x}.FLOW.yaml" for x in demo.FLOWS)):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x", encoding="utf-8")
    p = tmp_path / "mine"
    p.mkdir()
    (p / "s1.txt").write_text("Acme Corp makes widgets.", encoding="utf-8")
    (p / "protagonists.json").write_text('{"s1.txt": {"main_entity": "Acme Corp", "aliases": []}}', encoding="utf-8")
    seen = {}

    def precheck(cmd, **kw):
        seen["items"] = Path(cmd[-1]).read_text(encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout='["s1"]\n', stderr="")

    def stop(a, core_, bp_, flows, passages, subj, t0):
        seen.update(genre=a.genre_path, passages=[x.name for x in passages], subj=subj)
        raise SystemExit("stopped before the runner")

    monkeypatch.setattr(demo.subprocess, "run", precheck)
    monkeypatch.setattr(demo, "run_flows", stop)
    with pytest.raises(SystemExit, match="stopped before the runner"):
        demo.main(["extract", "--core", str(core), "--blueprint", str(bp), "--bundle", str(bp / "b.json"),
                   "--genre", str(bp / "g.yaml"), "--passages", str(p)])
    assert seen["genre"] == (bp / "g.yaml").resolve()
    assert seen["passages"] == ["s1.txt"]
    assert '"main_entity": "Acme Corp"' in seen["items"]
    assert seen["subj"]["s1.txt"]["mode"] == "title"

    # show-edge reads the edge's passage from --passages
    g = tmp_path / "g.json"
    g.write_text(json.dumps({"format": demo.GRAPH_FORMAT, "passages": [{"name": "s1.txt"}], "entities": [], "edges": [
        {"id": "e1", "passage": "s1.txt", "subject": "acme corp", "predicate": "makes", "object": "widgets",
         "sentence": "Acme Corp makes widgets.", "span": {"char_start": 0, "char_end": 24,
                                                        "surface_start": 0, "surface_end": 9}}]}), encoding="utf-8")
    demo.main(["show-edge", "e1", str(g), "--passages", str(p)])
    assert "sentence  [[Acme Corp]] makes widgets." in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------ model-free paths
PINNED_SCORE = """\
score: in-sample (training data); passages and gold facts are from the 2WikiMultihopQA training split
gold: gold-exhaustive.json, written by an AI reader with the edges in view; 23 verdicts checked by a person
gold_facts      49
edges           55
edges_true      34
edges_false     18
edges_ambiguous 2
edges_unjudged  1
gold_recovered  32
precision       0.654   in-sample (training data)
recall          0.653   in-sample (training data)
f1              0.653   in-sample (training data)

note: 1 of this graph's 55 edges carry no verdict in gold-exhaustive.json (it judged the earlier graph's edges), so \
the rows above undercount; scored by triple against its 49 gold facts instead:
triple_gold_facts     49
triple_edges_scored   55
triple_matched        28
triple_precision      0.509   in-sample (training data)
triple_recall         0.571   in-sample (training data)
triple_f1             0.538   in-sample (training data)
note: by triple, a true edge the 49 facts do not list counts against precision (a lower bound)
"""


def _demo():
    sys.path.insert(0, str(HERE))
    import demo
    return demo


def test_default_score_output_is_pinned():
    """The demo's own score of its saved graph, byte for byte (score --gold is a separate path)."""
    r = subprocess.run([sys.executable, str(HERE / "demo.py"), "score", str(HERE / "graph.saved.json")],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr
    assert r.stdout == PINNED_SCORE
    assert json.loads((HERE / "graph.saved.json").read_text(encoding="utf-8"))["content_sha256"].startswith("05dc4560")


def _edge(i, s, p, o, passage="item1.txt", sentence="x"):
    return {"id": i, "passage": passage, "subject": s, "predicate": p, "object": o, "sentence": sentence, "span": None}


def _key(tmp_path):
    k = tmp_path / "key"
    k.mkdir()
    fact = lambda s, p, o, ev, filer=False, sa=(), oa=(), issue=None: {
        "subject": s, "subject_aliases": list(sa), "subject_is_filer": filer, "predicate": p, "object": o,
        "object_aliases": list(oa), "evidence_id": ev, "known_issue": issue}
    key = {"0000000001-26-000001": [
               fact("ACME CORP, INC.", "acquired", "Brisel Analytics LLC", "ACME-001", True, oa=["Brisel"]),
               fact("ACME CORP, INC.", "competes_with", "Quellmark", "ACME-002", True),
               fact("Lorvane", "offers", "TessaFx", "ACME-003"),
               fact("ACME CORP, INC.", "offers", "Old Widget", "ACME-003", True, issue="arguably_wrong")],
           "0000000002-26-000002": [fact("Other Co", "acquired", "Brisel", "OTH-001")]}
    (k / "answer-key.json").write_text(json.dumps(key), encoding="utf-8")
    (k / "filings.json").write_text(json.dumps([
        {"accession": "0000000001-26-000001", "company": "Acme Corp, Inc.", "ticker": "ACME", "filer_names": ["Acme"]},
        {"accession": "0000000002-26-000002", "company": "Other Co", "ticker": "OTH", "filer_names": []}]),
        encoding="utf-8")
    (k / "evidence.json").write_text(json.dumps({
        "ACME-001": {"kind": "sentence", "text": "Acme acquired Brisel."},
        "ACME-002": {"kind": "sentence", "text": "We compete with Quellmark."},
        "ACME-003": {"kind": "sentence", "text": "Lorvane sells TessaFx."},
        "OTH-001": {"kind": "sentence", "text": "Other Co acquired Brisel."}}), encoding="utf-8")
    return k / "answer-key.json"


def test_score_gold_matching_rule(tmp_path):
    demo = _demo()
    key = demo.load_key(_key(tmp_path))
    g = {"edges": [
        _edge("a", "Acme", "acquired", "brisel"),                  # the filer's own name + an object alias: right
        _edge("b", "quellmark", "competes_with", "acme corp inc"), # reversed: either direction counts
        _edge("c", "Lorvane", "acquired", "TessaFx"),              # the pair, another relation: a pair, not right
        _edge("d", "acme", "offers", "old widget"),                # a fact with a known-issue code: counted as usual
        _edge("e", "acme", "offers", "New Widget"),                # no fact: counted against precision
        _edge("f", "acme", "located_in", "Ohio"),                  # a relation the key does not use: not scored
        _edge("g", "Acme Labs", "acquired", "Brisel"),             # exact names only: "acme labs" is not the filer
    ]}
    f = demo.key_filing(key, "acme")
    assert f == "0000000001-26-000001" and demo.key_filing(key, "0000000001-26-000001") == f
    s = demo.score_key(g, key, f)
    assert (s["facts"], s["right"], s["pairs"], s["flagged"]) == (4, 3, 4, 1)
    assert (s["edges_scored"], s["edges_matching"]) == (6, 3)    # a, b, d match; c, e, g do not; f is not scored
    assert [x["object"] for x in s["missed"]] == ["TessaFx"]
    assert sorted(e["id"] for e in s["no_fact"]) == ["c", "e", "g"]
    assert demo.key_fold("Brisel Analytics, L.L.C.") == "brisel analytics l l c"


def test_norm_drops_trademark_signs():
    """TM, R, SM, C and P signs become a separator before NFKD (which would spell TM and SM out as letters); plain
    names are unchanged."""
    demo = _demo()
    assert demo.norm("Intel® Arc™") == "intel arc"
    assert demo.norm("Simrad AutoCaptain™ Autonomous") == "simrad autocaptain autonomous"
    assert demo.norm("Acme℠ Labs© Sound℗") == "acme labs sound"
    for plain, folded in (("Intel Arc", "intel arc"), ("Gary Sinyor", "gary sinyor"), ("Ramessès II", "ramesses ii"),
                          ("Acme Corp., Inc.", "acme corp inc"), ("ArcTM", "arctm")):
        assert demo.norm(plain) == folded


def test_score_gold_cli(tmp_path, capsys):
    demo = _demo()
    key = _key(tmp_path)
    g = tmp_path / "g.json"
    g.write_text(json.dumps({"format": demo.GRAPH_FORMAT, "passages": [], "entities": [],
                             "edges": [_edge("a", "Acme", "acquired", "Brisel Analytics LLC")]}), encoding="utf-8")
    with pytest.raises(SystemExit, match="covers 2 filings"):
        demo.main(["score", str(g), "--gold", str(key)])
    with pytest.raises(SystemExit, match="not in the key"):
        demo.main(["score", str(g), "--gold", str(key), "--filing", "XYZ"])
    demo.main(["score", str(g), "--gold", str(key), "--filing", "ACME"])
    out = capsys.readouterr().out
    assert "right relations  1 of 4" in out and "pairs found      1 of 4" in out and "filing ACME" in out
    assert "LOWER BOUND" in out and "We compete with Quellmark." in out and "[known issue: arguably_wrong]" in out


def test_diff_all_and_json(tmp_path, capsys):
    demo = _demo()
    mk = lambda edges: {"format": demo.GRAPH_FORMAT, "passages": [], "entities": [], "edges": edges}
    a, b, out = tmp_path / "a.json", tmp_path / "b.json", tmp_path / "d.json"
    a.write_text(json.dumps(mk([_edge("1", "x", "p", "y", sentence="s1"), _edge("2", "x", "p", "z"),
                                _edge("3", "x", "q", "w", sentence="old")])), encoding="utf-8")
    b.write_text(json.dumps(mk([_edge("1", "x", "p", "y", sentence="s1"), _edge("4", "x", "p", "v"),
                                _edge("3", "x", "q", "w", sentence="new")])), encoding="utf-8")
    demo.main(["diff", str(a), str(b), "--all", "--json", str(out)])
    text = capsys.readouterr().out
    assert "1 added, 1 removed, 2 unchanged (1 with the sentence changed)" in text
    assert "= [1] x --p--> y" in text and "~ sentence changed; was: old" in text
    d = json.loads(out.read_text(encoding="utf-8"))
    assert [r["id"] for r in d["added"]] == ["4"] and [r["id"] for r in d["removed"]] == ["2"]
    assert [r.get("sentence_before") for r in d["unchanged"]] == [None, "old"]
    demo.main(["diff", str(a), str(b)])                     # without --all: as before, no unchanged rows
    assert "= [" not in capsys.readouterr().out


def test_missing_subject_entry_is_a_clear_error(tmp_path):
    demo = _demo()
    p = tmp_path / "mine"
    p.mkdir()
    for n in ("a.txt", "b.txt"):
        (p / n).write_text("text", encoding="utf-8")
    (p / "protagonists.json").write_text('{"a.txt": {"main_entity": "Acme"}}', encoding="utf-8")
    a = type("A", (), {"passages_dir": p})()
    with pytest.raises(SystemExit, match=r'no subject entry \("main_entity"\) for b.txt'):
        demo.subjects(a, tmp_path, sorted(p.glob("*.txt")))
    (p / "protagonists.json").unlink()
    with pytest.raises(SystemExit, match="needs a protagonists.json"):
        demo.subjects(a, tmp_path, sorted(p.glob("*.txt")))


# ------------------------------------------------------------------------------------------------ agentic option
def test_provider_options_reach_the_runner_only_when_given(tmp_path, monkeypatch):
    demo = _demo()
    seen = []
    monkeypatch.setattr(demo.subprocess, "Popen", lambda cmd, **kw: seen.append(cmd) or "proc")
    base = dict(python="py", bundle_path=tmp_path / "b.json", genre_path=tmp_path / "g.yaml",
                allow_model_download=False)
    a = type("A", (), {**base, "provider": None, "model": None, "upstream": None})()
    demo._start(a, tmp_path, tmp_path, "discovery_deep", [], tmp_path, "")
    assert "--provider" not in seen[-1] and "--model" not in seen[-1]
    a = type("A", (), {**base, "provider": "openrouter", "model": "m/x", "upstream": "host/fp8"})()
    demo._start(a, tmp_path, tmp_path, "agentic_flash", [], tmp_path, "")
    cmd = seen[-1]
    assert cmd[cmd.index("--flow") + 1] == "agentic_flash"
    assert cmd[cmd.index("--provider") + 1] == "openrouter" and cmd[cmd.index("--model") + 1] == "m/x"
    assert cmd[cmd.index("--upstream") + 1] == "host/fp8"


def test_field_data_reaches_the_runner_when_the_blueprint_has_it(tmp_path, monkeypatch):
    """A bundle that declares relationship fields (the finance example) is refused without --relationship-fields-data."""
    demo = _demo()
    seen = []
    monkeypatch.setattr(demo.subprocess, "Popen", lambda cmd, **kw: seen.append(cmd) or "proc")
    a = type("A", (), dict(python="py", bundle_path=tmp_path / "b.json", genre_path=tmp_path / "g.yaml",
                           allow_model_download=False))()
    demo._start(a, tmp_path, tmp_path, "discovery_deep", [], tmp_path, "")
    assert "--relationship-fields-data" not in seen[-1]
    (tmp_path / demo.FIELDS_DATA).mkdir(parents=True)
    demo._start(a, tmp_path, tmp_path, "discovery_deep", [], tmp_path, "")
    cmd = seen[-1]
    assert cmd[cmd.index("--relationship-fields-data") + 1] == str(tmp_path / demo.FIELDS_DATA)


def test_relationship_fields_are_shown_and_not_hashed(tmp_path, capsys):
    demo = _demo()
    out = {"admitted_entities": [{"object_id": "a", "surface": "Ann Lee", "verdict": "typed:PERSON"},
                                 {"object_id": "b", "surface": "Acme", "verdict": "typed:COMPANY"}],
           "relationships": [{"subject": "a", "predicate": "holds_position_at", "object": "b",
                              "evidence": "Ann Lee is a former director of Acme."}]}
    build = lambda o: demo.build_graph({"p.txt": demo.merge_passage([("f", o)])},
                                       {"p.txt": "Ann Lee is a former director of Acme."}, "sha")
    plain = build(out)
    assert "fields" not in plain["edges"][0]
    out["relationships"][0]["fields"] = [{"field": "tense", "value": "past", "raw": "former", "status": "parsed"}]
    g = build(out)
    assert g["edges"][0]["fields"] == [{"field": "tense", "value": "past", "raw": "former"}]
    assert demo.content_hash(g) == demo.content_hash(plain)
    f = tmp_path / "g.json"
    f.write_text(json.dumps(g), encoding="utf-8")
    demo.main(["show-edge", g["edges"][0]["id"], str(f)])
    assert "field     tense = \"past\"   (from 'former')" in capsys.readouterr().out


def test_agentic_precheck_refuses_before_any_run(tmp_path, monkeypatch):
    demo = _demo()
    for k in ("OPENROUTER_API_KEY", "GEMINI_API_KEY", "GOOGLE_GENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    a = type("A", (), {"python": sys.executable, "flow": "agentic_flash", "provider": None, "model": None})()
    with pytest.raises(SystemExit, match="calls an LLM: name it with --provider"):
        demo.llm_precheck(a, tmp_path)
    a.provider = "openrouter"
    with pytest.raises(SystemExit, match="and --model"):      # the engine picks no model either
        demo.llm_precheck(a, tmp_path)
    a.model = "m/x"
    with pytest.raises(SystemExit, match="set OPENROUTER_API_KEY"):
        demo.llm_precheck(a, tmp_path)
    monkeypatch.setenv("OPENROUTER_API_KEY", "not-a-key")
    monkeypatch.setattr(demo.subprocess, "run",
                        lambda *x, **k: subprocess.CompletedProcess(x, 1, stdout="", stderr="ModuleNotFoundError"))
    with pytest.raises(SystemExit, match="uv sync --extra openai"):
        demo.llm_precheck(a, tmp_path)
    monkeypatch.setattr(demo.subprocess, "run", lambda *x, **k: subprocess.CompletedProcess(x, 0, stdout="", stderr=""))
    demo.llm_precheck(a, tmp_path)                       # client and key present: no refusal
    a.provider = "nobody"
    with pytest.raises(SystemExit, match="one of openrouter, gemini, anthropic"):
        demo.llm_precheck(a, tmp_path)


def test_provider_options_on_a_deterministic_flow_are_refused(tmp_path):
    demo = _demo()
    with pytest.raises(SystemExit, match="apply to the agentic flows only"):
        demo.main(["extract", "--core", str(tmp_path), "--blueprint", str(tmp_path), "--provider", "openrouter"])


def test_score_adds_the_triple_rows_for_a_graph_with_unjudged_edges(tmp_path, capsys):
    demo = _demo()
    g = json.loads((HERE / "graph.saved.json").read_text(encoding="utf-8"))
    g["edges"] = [dict(e, id=f"new{i}") for i, e in enumerate(g["edges"])]       # a run whose edge ids are all new
    f = tmp_path / "g.json"
    f.write_text(json.dumps(g), encoding="utf-8")
    demo.main(["score", str(f)])
    out = capsys.readouterr().out
    assert out.startswith(PINNED_SCORE.split("gold_facts")[0])
    assert "edges_unjudged  55" in out and "carry no verdict" in out
    assert "triple_gold_facts     49" in out and "triple_precision" in out
