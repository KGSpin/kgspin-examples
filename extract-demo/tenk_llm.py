"""Two LLM pipelines on your own 10-K filings, scored against the sample answer key: KGSpin agentic and HippoRAG 2.

    python tenk_llm.py agentic  --filings ~/my-docs/tenk [--only WDAY] [--max-usd 5]
    python tenk_llm.py hipporag --filings ~/my-docs/tenk [--only WDAY] [--max-usd 5]
    python tenk_llm.py score    --filings ~/my-docs/tenk

Both call one model on OpenRouter (``OPENROUTER_API_KEY``). The model and the provider it is pinned to come from
``--model`` / ``--upstream``, else ``KGSPIN_TENK_MODEL`` / ``KGSPIN_TENK_UPSTREAM`` (also read from ``.env`` beside
this file), else the defaults below: a cheap model. See ``docs/ten-k-llm-runs.md``.

``--filings`` is a folder with one folder per filing, named by its ticker in the answer key, each holding the
filing's text (one ``.txt``) and a ``protagonists.json``, as in ``docs/bring-your-own-documents.md``:

    ~/my-docs/tenk/WDAY/workday-10k.txt
    ~/my-docs/tenk/WDAY/protagonists.json

* ``agentic``: kgspin-core's ``agentic_flash`` flow with the finance example bundle and the ``sec_filing`` document
  type, one runner process per filing (the command ``demo.py extract --flow agentic_flash`` runs). Run folders are
  kept, so each call's tokens are read from the engine's ledger.
* ``hipporag``: HippoRAG 2's own OpenIE step (version 2.0.0a4: its NER and triple prompts, two calls per chunk, its
  JSON repair and triple filter), on 2,000-character chunks, each sent as ``"{title}\\n{text}"``. HippoRAG's free-text
  predicates are then mapped onto the bundle's six relations by ``answer-keys/predicate-map.json`` (85 phrases,
  written from the relation definitions alone). One deviation from HippoRAG's code: its ``eval()`` of the model's
  reply is ``ast.literal_eval()`` here.
* Every run prints its tokens and the USD it spent (OpenRouter's own account usage, before and after), and stops
  starting new work once ``--max-usd`` is spent. Every graph is written in demo.py's graph format, so ``demo.py
  score --gold``, ``diff`` and ``show-edge`` work on it.

An LLM's answer varies by run, even at temperature 0: expect a different count each time.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import types
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_MODEL = "meta-llama/llama-3.1-8b-instruct"
DEFAULT_UPSTREAM = "deepinfra/fp8"
OPENROUTER = "https://openrouter.ai/api/v1"
BUNDLE = "examples/financial.compiled.json"
GENRE = "references/genres/sec_filing.GENRE.yaml"
KEY = HERE / "answer-keys" / "answer-key.json"
PREDICATE_MAP = HERE / "answer-keys" / "predicate-map.json"
HIPPORAG_VERSION = "2.0.0a4"
CHUNK_CHARS = 2000
CONCURRENCY = 4
MAX_PASSES = 4


def _load_demo():
    spec = importlib.util.spec_from_file_location("extract_demo", HERE / "demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


demo = _load_demo()


# ------------------------------------------------------------------------------------------------ settings, account
def read_env_file(path: Path) -> dict:
    """``KEY=value`` lines; ``#`` comments and blank lines skipped; surrounding quotes removed."""
    out = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip("'\"")
    return out


def settings(a) -> dict:
    env = {**read_env_file(HERE / ".env"), **os.environ}
    key = env.get("OPENROUTER_API_KEY")
    if not key and a.cmd != "score":
        raise SystemExit("set OPENROUTER_API_KEY (in the environment or in .env beside tenk_llm.py; see .env.example)")
    return {"key": key, "model": a.model or env.get("KGSPIN_TENK_MODEL") or DEFAULT_MODEL,
            "upstream": a.upstream or env.get("KGSPIN_TENK_UPSTREAM") or DEFAULT_UPSTREAM}


def _get(url: str, key: str | None = None) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"} if key else {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def account_usage(key: str) -> float:
    """The key's total spend so far, in USD, as OpenRouter reports it."""
    return float(_get(f"{OPENROUTER}/key", key)["data"]["usage"])


def endpoint_price(model: str, upstream: str) -> dict:
    """The pinned endpoint's list price (USD per token) and quantization, from OpenRouter's public model list."""
    for e in _get(f"{OPENROUTER}/models/{model}/endpoints")["data"]["endpoints"]:
        if e.get("tag") == upstream:
            return {"prompt": float(e["pricing"]["prompt"]), "completion": float(e["pricing"]["completion"]),
                    "quantization": e.get("quantization"), "provider": e.get("provider_name"),
                    "context_length": e.get("context_length")}
    raise SystemExit(f"{model}: no endpoint {upstream!r} on OpenRouter (pass --upstream; see the model's page)")


class Spend:
    """Spent USD so far in this run (account usage now minus at start), checked before new work starts."""

    def __init__(self, key: str, cap: float | None):
        self.key, self.cap, self.start = key, cap, account_usage(key)

    def spent(self) -> float:
        return round(account_usage(self.key) - self.start, 6)

    def over(self) -> bool:
        return self.cap is not None and self.spent() >= self.cap


# ------------------------------------------------------------------------------------------------ filings
def filings(root: Path, only: list | None) -> list[dict]:
    key = demo.load_key(KEY)
    out = []
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        if only and d.name not in only:
            continue
        txt = sorted(d.glob("*.txt"))
        if len(txt) != 1:
            raise SystemExit(f"{d}: needs exactly one .txt file (the filing's text), found {len(txt)}")
        try:
            acc = demo.key_filing(key, d.name)
        except SystemExit:
            acc = None
        out.append({"ticker": d.name, "dir": d, "text": txt[0], "accession": acc})
    if not out:
        raise SystemExit(f"{root}: no filing folders")
    return out


def _subject(f: dict) -> dict:
    prot = json.loads((f["dir"] / "protagonists.json").read_text(encoding="utf-8"))
    s = prot.get(f["text"].name) or {}
    if not str(s.get("main_entity") or "").strip():
        raise SystemExit(f"{f['dir'] / 'protagonists.json'}: no main_entity for {f['text'].name}")
    return {"main_entity": s["main_entity"], "aliases": [x for x in s.get("aliases") or [] if demo.usable_alias(x)]}


# ------------------------------------------------------------------------------------------------ agentic
def agentic_one(f: dict, s: dict, out: Path, core: Path, bp: Path, py: str) -> dict:
    """One filing through kgspin-core's runner (the command demo.py builds), its run folder kept."""
    run = out / "runs" / f["ticker"]
    stem = f["text"].stem
    d = run / "core-out"
    (d / stem).mkdir(parents=True, exist_ok=True)
    subj = demo.subjects(argparse.Namespace(passages_dir=f["dir"], python=py), core, [f["text"]])[f["text"].name]
    entry = {"doc": stem, "path": str(f["text"]), "out": str(d / stem)}
    if subj["mode"] == "title":
        entry["main_entity"] = subj["main_entity"]
        if subj["aliases"]:
            entry["main_entity_alias"] = subj["aliases"]
    else:
        entry["no_protagonist"] = True

    def runner(e: dict, tag: str) -> int:
        (run / f"docs{tag}.json").write_text(json.dumps([e]), encoding="utf-8")
        cmd = [py, str(core / demo.RUNNER), "--docs", str(run / f"docs{tag}.json"), "--native", str(bp / BUNDLE),
               "--genre", str(bp / GENRE), "--flow", "agentic_flash", "--flow-dir", str(bp / demo.FLOW_DIR),
               "--out", str(d), "--docs-results", str(run / f"results{tag}.json"),
               "--relationship-fields-data", str(bp / demo.FIELDS_DATA),
               "--provider", "openrouter", "--model", S["model"], "--upstream", S["upstream"]]
        with open(run / f"runner{tag}.log", "w") as log:
            return subprocess.run(cmd, cwd=str(core), env={**demo._env(core), "OPENROUTER_API_KEY": S["key"]},
                                  stdout=log, stderr=subprocess.STDOUT, check=False).returncode

    rc = runner(entry, "")
    o = d / stem / f"{stem}-output.json"
    if rc in (0, 4) and o.is_file() and json.loads(o.read_text(encoding="utf-8")).get("run_refused"):
        subj["fell_back_in"] = ["agentic_flash"]           # the subject never seated: run with no subject
        o.unlink()
        rc = runner({"doc": stem, "path": str(f["text"]), "out": str(d / stem), "no_protagonist": True}, "-2")
    if rc != 0 or not o.is_file():
        raise SystemExit(f"{f['ticker']}: the runner exited {rc}; see {run}/runner*.log")
    res = json.loads(o.read_text(encoding="utf-8"))
    text = f["text"].read_text(encoding="utf-8")
    merged = {f["text"].name: demo.merge_passage([("agentic_flash", res)])}
    meta = {"engine": demo.engine_record(core), "bundle_label": res.get("bundle"),
            "flow_sha256": {"agentic_flash": [res.get("flow_sha256")]}}
    g = demo.build_graph(merged, {f["text"].name: text}, hashlib.sha256((bp / BUNDLE).read_bytes()).hexdigest(),
                         {f["text"].name: subj}, ("agentic_flash",), meta)
    g["llm_request"] = {"provider": "openrouter", "model": S["model"], "upstream": S["upstream"]}
    g["content_sha256"] = demo.content_hash(g)
    tok = ledger_tokens(d / stem / f"{stem}-ledger.jsonl")
    return {"graph": g, "tokens": tok, "chars": len(text)}


def ledger_tokens(path: Path) -> dict:
    """Calls and tokens from the engine's ledger: every event whose inputs carry ``tokens_in`` / ``tokens_out``."""
    calls = tin = tout = 0
    if path.is_file():
        for line in path.open(encoding="utf-8"):
            if '"tokens_out"' not in line:
                continue
            inp = (json.loads(line).get("inputs") or {})
            if "tokens_out" in inp:
                calls += 1
                tin += int(inp.get("tokens_in") or 0)
                tout += int(inp.get("tokens_out") or 0)
    return {"calls": calls, "prompt_tokens": tin, "completion_tokens": tout}


# ------------------------------------------------------------------------------------------------ hipporag
PIECE = re.compile(r"(?<=[.!?])\s+|\n+")
FY = re.compile(r"fiscal\s+year\s+ended\s+([A-Z][a-z]+\s+\d{1,2},\s+(\d{4}))", re.I)


def pieces(text: str) -> list[str]:
    return [p for p in (" ".join(x.split()) for x in PIECE.split(text)) if p]


def windows(p: str, n: int) -> list[str]:
    out, cur = [], ""
    for w in p.split(" "):
        if cur and len(cur) + 1 + len(w) > n:
            out.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    if cur:
        out.append(cur)
    return out


def chunk(text: str, n: int = CHUNK_CHARS) -> list[str]:
    """HippoRAG 2.0.0a4 ships no chunker: sentence-boundary packing. Split at ``[.!?]`` + whitespace and at line
    breaks, collapse whitespace, then pack pieces in order, joined by one space, while <= n characters; a longer
    piece is cut at whitespace into <= n windows. No overlap."""
    out, cur = [], ""
    for p in pieces(text):
        for q in ([p] if len(p) <= n else windows(p, n)):
            if cur and len(cur) + 1 + len(q) > n:
                out.append(cur)
                cur = q
            else:
                cur = f"{cur} {q}" if cur else q
    if cur:
        out.append(cur)
    return out


def title(text: str, main_entity: str) -> str:
    m = FY.search(text)
    return f"{main_entity} Form 10-K fiscal year {m.group(2) if m else None}"


def hipporag_modules():
    """HippoRAG's prompt templates and its JSON helpers, from the installed ``hipporag`` package, WITHOUT running
    the package's ``__init__`` (which imports its whole retrieval stack: torch, vllm, ...)."""
    spec = importlib.util.find_spec("hipporag")
    if spec is None or not spec.submodule_search_locations:
        raise SystemExit(f"hipporag is not installed: pip install --no-deps hipporag=={HIPPORAG_VERSION} "
                         "(see docs/ten-k-llm-runs.md)")
    if "hipporag" not in sys.modules:
        pkg = types.ModuleType("hipporag")
        pkg.__path__ = list(spec.submodule_search_locations)
        sys.modules["hipporag"] = pkg
    from importlib.metadata import version
    from hipporag.prompts.prompt_template_manager import PromptTemplateManager
    from hipporag.utils.llm_utils import filter_invalid_triples, fix_broken_generated_json
    if version("hipporag") != HIPPORAG_VERSION:
        raise SystemExit(f"hipporag {version('hipporag')} is installed; this run is defined on {HIPPORAG_VERSION}")
    ptm = PromptTemplateManager(role_mapping={"system": "system", "user": "user", "assistant": "assistant"})
    return ptm, fix_broken_generated_json, filter_invalid_triples


NER_RE = re.compile(r'\{[^{}]*"named_entities"\s*:\s*\[[^\]]*\][^{}]*\}', re.DOTALL)
TRIPLE_RE = re.compile(r'\{[^{}]*"triples"\s*:\s*\[[^\]]*\][^{}]*\}', re.DOTALL)


def parse_reply(reply: str, finish: str, pattern, field: str, fix) -> list:
    """HippoRAG's own parse (openie_openai.py), with ``ast.literal_eval`` in place of ``eval``."""
    real = fix(reply) if finish == "length" else reply
    m = pattern.search(real)
    return [] if m is None else ast.literal_eval(m.group())[field]


class Caller:
    """One OpenRouter chat call, HippoRAG's sampling (temperature 0, one choice, no token cap, no response
    format), pinned to one provider endpoint with no fallback. Thread-safe token counts."""

    def __init__(self):
        from openai import OpenAI
        self.client = OpenAI(base_url=OPENROUTER, api_key=S["key"], max_retries=3, timeout=180)
        self.lock = threading.Lock()
        self.calls = self.prompt_tokens = self.completion_tokens = self.failed = 0

    def __call__(self, messages: list) -> tuple[str, str]:
        r = self.client.chat.completions.create(
            model=S["model"], messages=messages, temperature=0, n=1,
            extra_body={"provider": {"order": [S["upstream"]], "allow_fallbacks": False}})
        with self.lock:
            self.calls += 1
            if r.usage:
                self.prompt_tokens += r.usage.prompt_tokens or 0
                self.completion_tokens += r.usage.completion_tokens or 0
        return r.choices[0].message.content or "", r.choices[0].finish_reason or ""


def openie_chunk(passage: str, ptm, fix, filt, call: Caller) -> dict:
    """NER, then triples given the entities: HippoRAG's ``OpenIE.openie`` for one chunk. A transport failure
    raises (the chunk is retried in a later pass); a reply that does not parse keeps an empty list, as HippoRAG
    does, and is flagged."""
    out = {"ner_parse_failed": False, "triples_parse_failed": False}
    reply, fin = call(ptm.render(name="ner", passage=passage))
    try:
        ents = list(dict.fromkeys(parse_reply(reply, fin, NER_RE, "named_entities", fix)))
    except Exception:
        ents, out["ner_parse_failed"] = [], True
    reply, fin = call(ptm.render(name="triple_extraction", passage=passage,
                                 named_entity_json=json.dumps({"named_entities": ents})))
    try:
        triples = filt(triples=parse_reply(reply, fin, TRIPLE_RE, "triples", fix))
    except Exception:
        triples, out["triples_parse_failed"] = [], True
    return {"extracted_entities": ents, "extracted_triples": [list(t) for t in triples], **out}


def hipporag_one(f: dict, s: dict, out: Path, mods, spend: Spend) -> dict:
    ptm, fix, filt = mods
    text = f["text"].read_text(encoding="utf-8")
    t = title(text, s["main_entity"])
    chunks = chunk(text)
    passages = [f"{t}\n{c}" for c in chunks]
    call, done = Caller(), {}
    for _ in range(MAX_PASSES):
        todo = [i for i in range(len(passages)) if i not in done]
        if not todo or spend.over():
            break
        with ThreadPoolExecutor(CONCURRENCY) as ex:
            futs = {i: ex.submit(openie_chunk, passages[i], ptm, fix, filt, call) for i in todo}
            for i, fu in futs.items():
                try:
                    done[i] = fu.result()
                except Exception as e:                       # transport: retried next pass
                    call.failed += 1
                    print(f"  {f['ticker']} chunk {i}: {type(e).__name__}: {str(e)[:120]}", file=sys.stderr)
    docs = [{"idx": hashlib.md5(passages[i].encode()).hexdigest(), "chunk_no": i, "title": t,
             "passage": passages[i], **done[i]} for i in sorted(done)]
    save = {"doc_id": f"edgar:{f['accession']}" if f["accession"] else f["ticker"], "docs": docs}
    return {"save": save, "chunks": len(passages), "returned": len(done), "title": t,
            "tokens": {"calls": call.calls, "prompt_tokens": call.prompt_tokens,
                       "completion_tokens": call.completion_tokens, "transport_failures": call.failed},
            "chars": len(text), "chunk_texts": chunks}


def norm_pred(p: str, lemma: dict) -> str:
    """The map's predicate normalisation: lower-case, non-alphanumerics to spaces, one leading auxiliary dropped
    ("is", "has been", ...), each word through the map's lemma table."""
    s = " ".join(re.sub(r"[^a-z0-9]+", " ", str(p).lower().replace("_", " ")).split())
    for aux in ("has been", "have been", "had been", "is", "was", "are", "were", "has", "had", "have", "be", "been"):
        if s.startswith(aux + " "):
            s = s[len(aux) + 1:]
            break
    return " ".join(lemma.get(w, w) for w in s.split())


def load_map(path: Path) -> tuple[dict, dict]:
    m = json.loads(path.read_text(encoding="utf-8"))
    out = {}
    for k, phrases in m["phrases"].items():
        rel, _, inv = k.partition("|")
        for ph in phrases:
            out.setdefault(ph, (rel, bool(inv)))
    return out, m["lemma"]


def conform(save: dict, fname: str, text: str, pmap: dict, lemma: dict) -> dict:
    """HippoRAG's triples as a demo.py graph of the bundle's relations: a triple whose predicate the map names
    becomes an edge of that relation (subject and object swapped for an inverse phrase); the rest are dropped."""
    edges, ents = {}, {}
    for c in save["docs"]:
        body = c["passage"].split("\n", 1)[1]
        for s, p, o in c["extracted_triples"]:
            m = pmap.get(norm_pred(p, lemma))
            if not m:
                continue
            rel, inv = m
            a, b = (o, s) if inv else (s, o)
            ka, kb = demo.norm(a), demo.norm(b)
            if not ka or not kb:
                continue
            for k, surf in ((ka, a), (kb, b)):
                ents.setdefault(k, {"passage": fname, "name": k, "surface": surf, "types": [], "flows": ["hipporag2"]})
            key = (ka, rel, kb)
            if key not in edges:
                edges[key] = {"id": demo._edge_id(fname, ka, rel, kb, c["chunk_no"]), "passage": fname,
                              "subject": ka, "predicate": rel, "object": kb, "sentence": body, "span": None,
                              "flows": ["hipporag2"], "raw_predicate": p, "chunk_no": c["chunk_no"]}
    g = {"format": demo.GRAPH_FORMAT, "content_sha256": None, "bundle_sha256": None, "bundle_label": None,
         "engine": {"package": "hipporag", "version": HIPPORAG_VERSION}, "flows": ["hipporag2"], "flow_sha256": None,
         "passages": [{"name": fname, "chars": len(text), "sha256": hashlib.sha256(text.encode()).hexdigest(),
                       "subject": None}],
         "entities": sorted(ents.values(), key=lambda e: e["name"]),
         "edges": sorted(edges.values(), key=lambda e: (e["subject"], e["predicate"], e["object"], e["id"]))}
    g["content_sha256"] = demo.content_hash(g)
    return g


# ------------------------------------------------------------------------------------------------ score
def score_all(out: Path, fs: list[dict]) -> dict:
    key = demo.load_key(KEY)
    rows = []
    for f in fs:
        p = out / f"{f['ticker']}.json"
        if not p.is_file() or not f["accession"]:
            continue
        s = demo.score_key(demo.load(p), key, f["accession"])
        # No precision: the key lists a sample of true facts, so an edge it does not list is not a false positive.
        rows.append({k: s[k] for k in ("ticker", "facts", "right", "pairs", "edges")})
    tot = {"facts": sum(r["facts"] for r in rows), "right": sum(r["right"] for r in rows),
           "pairs": sum(r["pairs"] for r in rows)}
    for r in rows:
        print(f"  {r['ticker']:<6} right relations {r['right']:>4} of {r['facts']:<4} pairs {r['pairs']:>4}  "
              f"edges {r['edges']:>5}")
    print(f"  total  right relations {tot['right']} of {tot['facts']}  (pairs {tot['pairs']}); one run, varies by run")
    return {"filings": rows, "total": tot}


# ------------------------------------------------------------------------------------------------ main
S: dict = {}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=("agentic", "hipporag", "score"))
    ap.add_argument("--filings", type=Path, required=True, help="one folder per filing, named by its ticker")
    ap.add_argument("--only", nargs="*", help="these tickers only (a smoke run: start with your longest filing)")
    ap.add_argument("--out", type=Path, default=None, help="default: tenk-<cmd>/ here (score: both)")
    ap.add_argument("--model", default=None, help=f"OpenRouter model id (default {DEFAULT_MODEL})")
    ap.add_argument("--upstream", default=None, help=f"the provider endpoint to pin (default {DEFAULT_UPSTREAM})")
    ap.add_argument("--max-usd", type=float, default=None, help="start no new filing (or retry pass) once spent")
    ap.add_argument("--core", default=str(HERE.parents[1] / "kgspin-core"))
    ap.add_argument("--blueprint", default=str(HERE.parents[1] / "kgspin-blueprint"))
    ap.add_argument("--python", default=sys.executable, help="agentic: the interpreter with kgspin-core installed")
    ap.add_argument("--map", type=Path, default=PREDICATE_MAP, help="hipporag: the predicate map")
    a = ap.parse_args(argv)
    S.update(settings(a))
    fs = filings(a.filings.expanduser().resolve(), a.only)
    if a.cmd == "score":
        for c in ("agentic", "hipporag"):
            o = a.out or HERE / f"tenk-{c}"
            if o.is_dir():
                print(f"{c} ({o})")
                score_all(o, fs)
        return 0
    out = (a.out or HERE / f"tenk-{a.cmd}").resolve()
    out.mkdir(parents=True, exist_ok=True)
    price = endpoint_price(S["model"], S["upstream"])
    spend = Spend(S["key"], a.max_usd)
    head = {"pipeline": a.cmd, "model": S["model"], "upstream": S["upstream"], **{f"price_{k}": v for k, v in
            price.items()}, "temperature": 0, "started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    print(json.dumps(head))
    core, bp = Path(a.core).resolve(), Path(a.blueprint).resolve()
    mods = hipporag_modules() if a.cmd == "hipporag" else None
    pmap, lemma = load_map(a.map) if a.cmd == "hipporag" else (None, None)
    records = []
    for f in fs:
        if spend.over():
            print(f"stopped before {f['ticker']}: USD {spend.spent()} spent of --max-usd {a.max_usd}")
            break
        t0, u0 = time.time(), spend.spent()
        s = _subject(f)
        if a.cmd == "agentic":
            r = agentic_one(f, s, out, core, bp, a.python)
            g = r["graph"]
        else:
            r = hipporag_one(f, s, out, mods, spend)
            (out / "save").mkdir(exist_ok=True)
            (out / "save" / f"{f['ticker']}.openie.json").write_text(json.dumps(r["save"], ensure_ascii=False,
                                                                                indent=1), encoding="utf-8")
            g = conform(r["save"], f["text"].name, f["text"].read_text(encoding="utf-8"), pmap, lemma)
            g["llm_request"] = {"provider": "openrouter", "model": S["model"], "upstream": S["upstream"]}
        (out / f"{f['ticker']}.json").write_text(json.dumps(g, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        rec = {"ticker": f["ticker"], "accession": f["accession"], "chars": r["chars"], **r["tokens"],
               "usd": round(spend.spent() - u0, 6), "wall_s": round(time.time() - t0, 1), "edges": len(g["edges"])}
        if a.cmd == "hipporag":
            rec.update(chunks=r["chunks"], returned=r["returned"], title=r["title"])
        records.append(rec)
        print(json.dumps(rec), flush=True)
    run = {**head, "finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "usd_spent": spend.spent(),
           "filings": records}
    print(f"{a.cmd}: USD {run['usd_spent']} spent (OpenRouter account usage); graphs in {out}")
    run["score"] = score_all(out, fs)
    (out / f"run-{int(time.time())}.json").write_text(json.dumps(run, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
