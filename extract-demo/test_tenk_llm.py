"""tenk_llm.py without a network or a model: chunking, the predicate map, the reply parse, the conformed graph,
the ledger token count and the settings file.

    python -m pytest extract-demo/test_tenk_llm.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tenk_llm as T  # noqa: E402


def test_chunk_packs_sentences_and_cuts_long_pieces():
    text = "One two. Three four!\nFive six seven eight nine ten."
    assert T.chunk(text, 20) == ["One two. Three four!", "Five six seven eight", "nine ten."]
    assert all(len(c) <= 20 for c in T.chunk("word " * 50, 20))
    assert T.chunk("  \n\n ") == []


def test_title_reads_the_fiscal_year():
    assert T.title("For the fiscal year ended January 31, 2026", "WORKDAY, INC.") == \
        "WORKDAY, INC. Form 10-K fiscal year 2026"
    assert T.title("no year here", "X") == "X Form 10-K fiscal year None"


def test_the_map_has_85_phrases_and_six_relations():
    pmap, lemma = T.load_map(T.PREDICATE_MAP)
    m = json.loads(T.PREDICATE_MAP.read_text())
    assert sum(len(v) for v in m["phrases"].values()) == 85
    assert {r for r, _ in pmap.values()} == {"acquired", "competes_with", "divested", "holds_position_at",
                                              "is_subsidiary_of", "offers"}
    assert pmap[T.norm_pred("has acquired", lemma)] == ("acquired", False)
    assert pmap[T.norm_pred("was acquired by", lemma)] == ("acquired", True)
    assert pmap[T.norm_pred("Competes_With", lemma)] == ("competes_with", False)
    assert T.norm_pred("located in", lemma) not in pmap


def test_parse_reply_is_literal_only():
    fix = lambda s: s
    ok = 'Sure: {"triples": [["A", "acquired", "B"]]} done'
    assert T.parse_reply(ok, "stop", T.TRIPLE_RE, "triples", fix) == [["A", "acquired", "B"]]
    assert T.parse_reply("nothing", "stop", T.NER_RE, "named_entities", fix) == []
    with pytest.raises((ValueError, SyntaxError)):
        T.parse_reply('{"named_entities": [__import__("os").getcwd()]}', "stop", T.NER_RE, "named_entities", fix)


def test_conform_maps_inverts_and_drops():
    pmap, lemma = T.load_map(T.PREDICATE_MAP)
    save = {"doc_id": "edgar:1", "docs": [{"chunk_no": 0, "passage": "T\nbody", "extracted_triples": [
        ["Acme Inc.", "acquired", "Beta"], ["Gamma", "was acquired by", "Acme Inc."],
        ["Acme Inc.", "is located in", "Ohio"], ["Acme Inc.", "acquired", "Beta"]]}]}
    g = T.conform(save, "f.txt", "text", pmap, lemma)
    assert [(e["subject"], e["predicate"], e["object"]) for e in g["edges"]] == \
        [("acme inc", "acquired", "beta"), ("acme inc", "acquired", "gamma")]
    assert g["format"] == T.demo.GRAPH_FORMAT and g["content_sha256"]


def test_conformed_graph_scores_with_demo(tmp_path):
    pmap, lemma = T.load_map(T.PREDICATE_MAP)
    save = {"doc_id": "x", "docs": [{"chunk_no": 0, "passage": "T\nb",
                                     "extracted_triples": [["Workday", "acquired", "FlowiseAI, Inc."]]}]}
    g = T.conform(save, "f.txt", "t", pmap, lemma)
    key = T.demo.load_key(T.KEY)
    acc = T.demo.key_filing(key, "WDAY")
    assert T.demo.score_key(g, key, acc)["right"] >= 1


def test_ledger_tokens(tmp_path):
    p = tmp_path / "l.jsonl"
    p.write_text("\n".join(json.dumps(x) for x in (
        {"mechanism": "agentic_call", "inputs": {"tokens_in": 10, "tokens_out": 3}},
        {"mechanism": "other", "inputs": {"x": 1}},
        {"mechanism": "agentic_call", "inputs": {"tokens_in": 5, "tokens_out": 2}})) + "\n")
    assert T.ledger_tokens(p) == {"calls": 2, "prompt_tokens": 15, "completion_tokens": 5}
    assert T.ledger_tokens(tmp_path / "none.jsonl")["calls"] == 0


def test_env_file(tmp_path):
    p = tmp_path / ".env"
    p.write_text("# c\nKGSPIN_TENK_MODEL='m/x'\n\nOPENROUTER_API_KEY=abc\n")
    assert T.read_env_file(p) == {"KGSPIN_TENK_MODEL": "m/x", "OPENROUTER_API_KEY": "abc"}


def test_env_example_names_the_key_and_the_default_model():
    ex = (HERE / ".env.example").read_text()
    assert re.search(r"^OPENROUTER_API_KEY=\s*$", ex, re.M)
    assert f"KGSPIN_TENK_MODEL={T.DEFAULT_MODEL}" in ex and f"KGSPIN_TENK_UPSTREAM={T.DEFAULT_UPSTREAM}" in ex
