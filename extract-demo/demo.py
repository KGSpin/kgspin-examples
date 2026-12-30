"""extract-demo: extract a small knowledge graph from a few Wikipedia passages with kgspin-core, then score it,
diff it and inspect its edges. No LLM, no API key, CPU only. Standard library only; it runs kgspin-core's own
runner (scripts/spec/run_extract.py) as a subprocess, once per flow.

The graph is built the way the 2Wiki benchmark's deterministic arm builds its graph: the flows ``discovery_deep``
and ``fan_out_deep`` each run on every passage, and their outputs are merged per passage (``merge_passage``).

    python demo.py extract [--out graph.json]       # build the graph; prints its content hash and stats
    python demo.py score   [graph.json]              # precision / recall / F1 against gold-exhaustive.json
    python demo.py score   G.json --gold KEY.json   # against an answer key for your own documents
    python demo.py diff    A.json B.json             # edges added and removed, with their source sentences
                                                     # (--all: unchanged too; --json OUT: the lists as JSON)
    python demo.py show-edge ID [graph.json]         # one edge, its sentence, the span marked
    python demo.py make-records [graph.json]            # canonical records from the passages' titles -> records.json
    python demo.py resolve [graph.json]              # raw + canonical identity per entity (kgspin-loom) -> graph.resolved.json

Layout assumed: this folder is kgspin-examples/extract-demo/, and kgspin-core and kgspin-blueprint are
checked out next to kgspin-examples. Override with --core / --blueprint / --python (on ``extract``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUNDLE = "examples/twowiki.compiled.json"                   # in kgspin-blueprint: schema 6.3.55, 12 self-reference words
GENRE = "references/genres/news_article.GENRE.yaml"         # in kgspin-blueprint
#: the two deep flows, merged in this order (the first flow's copy of a duplicate is kept)
FLOWS = ("discovery_deep", "fan_out_deep")
#: the other public flows a run can name alone (docs/choosing-a-pipeline.md); the agentic ones call an LLM
OTHER_FLOWS = ("discovery_rapid", "discovery_balanced", "fan_out_rapid", "fan_out_balanced")
AGENTIC_FLOWS = ("agentic_flash", "agentic_analyst")
#: the LLM providers an agentic flow can call: the client package each needs, and the key it reads
PROVIDERS = {"openrouter": ("openai", "openai", ("OPENROUTER_API_KEY",)),
             "gemini": ("google.genai", "gemini", ("GEMINI_API_KEY", "GOOGLE_GENAI_API_KEY")),
             "anthropic": ("anthropic", "anthropic", ("ANTHROPIC_API_KEY",))}
#: which pipeline(s) extract: one flow, or "both" merged per passage (the same merge the 2Wiki benchmark's graph uses); --flow
DEFAULT_FLOW = "both"
FLOW_DIR = "references/flows"                               # in kgspin-blueprint: the flows the benchmark ran
RUNNER = "scripts/spec/run_extract.py"                      # in kgspin-core
#: in kgspin-blueprint: the word lists the engine needs when a bundle declares relationship fields (the finance example
#: does; the engine refuses to start without them, and ignores them for a bundle that declares none)
FIELDS_DATA = "references/lexicon/relationship-fields-en-0.2.0"
#: the run's environment: CPU inference, fixed hash seed and thread count, so two runs give the same graph
ENV = {"KGSPIN_INFERENCE_BACKEND": "torch-cpu", "PYTHONHASHSEED": "0", "OMP_NUM_THREADS": "4",
       "MKL_NUM_THREADS": "4"}
GRAPH_FORMAT = "deterministic-extract-demo-graph/1"


# ------------------------------------------------------------------------------------------------ helpers
def _name(object_id: str) -> str:
    """The engine's object id (``namespace:normalised name``) without its namespace."""
    return str(object_id).split(":", 1)[-1]


_NON_ALNUM = re.compile(r"[^a-z0-9]+")
#: trademark-type signs (TM, R, SM, C, P), each made a separator BEFORE NFKD: NFKD spells TM and SM out as letters,
#: which would turn "Intel® Arc™" into "intel arctm"
_MARK_SIGNS = str.maketrans({c: " " for c in "\u2122\u00ae\u2120\u00a9\u2117"})
IN_SAMPLE = "in-sample (training data)"


def norm(s: object) -> str:
    """Matching key: trademark-type signs dropped, accents folded, case folded, every run of non-alphanumerics one
    space."""
    s = unicodedata.normalize("NFKD", str(s).translate(_MARK_SIGNS))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return _NON_ALNUM.sub(" ", s.casefold()).strip()


def merge_passage(outputs: list[tuple[str, dict]]) -> dict:
    """One passage, ``[(flow, runner output), ...]`` in flow order -> the merged output (the benchmark's rule):

    * entities: one node per ``norm(surface)``, never split by type; the first flow's surface is kept and every type
      label from either flow is kept on it;
    * edges: every admitted edge of either flow (both ends admitted), exact duplicates under
      ``(norm(subject), predicate, norm(object))`` kept once (the first flow's copy, with its sentence and span).
    Every merged item records the flows that produced it."""
    ents: dict[str, dict] = {}
    rels: dict[tuple, dict] = {}
    for flow, out in outputs:
        by_id = {}
        for e in out.get("admitted_entities") or []:
            k = norm(e["surface"])
            by_id[str(e["object_id"])] = k
            t = str(e.get("verdict", "")).removeprefix("typed:")
            if k not in ents:
                ents[k] = {"surface": str(e["surface"]), "types": [t], "flows": [flow]}
            else:
                ents[k]["flows"] += [] if flow in ents[k]["flows"] else [flow]
                ents[k]["types"] += [] if t in ents[k]["types"] else [t]
        for r in out.get("relationships") or []:
            s, o = by_id.get(str(r["subject"])), by_id.get(str(r["object"]))
            if s is None or o is None:
                continue
            key = (s, str(r.get("predicate", "")), o)
            if key not in rels:
                rels[key] = {**r, "flows": [flow]}
            elif flow not in rels[key]["flows"]:
                rels[key]["flows"].append(flow)
    return {"entities": ents, "relationships": rels}


#: per-edge provenance copied from the engine's output: shown in the file, but NOT part of the graph hash (a model's
#: last digits may differ across machines; the hash covers what the graph says, not how sure the engine was)
PROVENANCE_KEYS = ("confidence", "evidence", "rule", "ledger_event_id", "fields")


def content_hash(graph: dict) -> str:
    """sha256 of the graph's content only: passages, entities, and each edge's triple, sentence, span and flows (no
    timings, no paths, no confidences or other provenance fields)."""
    body = {"passages": graph["passages"], "entities": graph["entities"],
            "edges": [{k: v for k, v in e.items() if k not in PROVENANCE_KEYS} for e in graph["edges"]]}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _edge_id(passage: str, s: str, p: str, o: str, start) -> str:
    return hashlib.sha256(f"{passage}|{s}|{p}|{o}|{start}".encode()).hexdigest()[:10]


def load(path: str | Path) -> dict:
    g = json.loads(Path(path).read_text(encoding="utf-8"))
    if g.get("format") != GRAPH_FORMAT:
        raise SystemExit(f"{path}: not an extract-demo graph")
    return g


# ------------------------------------------------------------------------------------------------ extract
def _edge_provenance(r: dict) -> dict:
    """What the engine's own output records for one edge, copied as it is (nothing derived): its confidence, the
    evidence producers that fired and the admission mass against its floor, and the rule / ledger event that
    admitted it."""
    col = r.get("evidence_collapse") or {}
    rp = r.get("rule_provenance") or {}
    r4 = lambda x: round(x, 4) if isinstance(x, float) else x         # shown rounded; not in the hash
    return {"confidence": r4(r.get("confidence")),
            "evidence": {"producers": {k: r4(v) for k, v in (r.get("producers") or {}).items()},
                         "source": r.get("evidence_source"),
                         "admission": {k: r4(col.get(k)) for k in ("mass", "floor", "admitted")},
                         "contributors": [{k: r4(c.get(k)) for k in ("producer", "confidence", "weight", "mass")}
                                          for c in col.get("contributors") or []]},
            "rule": {k: rp.get(k) for k in ("event_id", "mechanism", "step", "formation_step")},
            "ledger_event_id": (r.get("decision") or {}).get("ledger_event_id"),
            # a bundle that declares relationship fields (finance: when, tense): the values the sentence states
            **({"fields": [{k: f.get(k) for k in ("field", "value", "raw")} for f in r["fields"]]}
               if r.get("fields") else {})}


def engine_record(core: Path) -> dict:
    """kgspin-core's version (pyproject.toml) and commit (``git rev-parse HEAD`` of the checkout; null when the
    checkout is not a git repository)."""
    m = re.search(r'^version\s*=\s*"([^"]+)"', (core / "pyproject.toml").read_text(encoding="utf-8"), re.MULTILINE)
    r = subprocess.run(["git", "-C", str(core), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    return {"package": "kgspin-core", "version": m.group(1) if m else None,
            "commit": r.stdout.strip() if r.returncode == 0 else None}


def build_graph(merged: dict[str, dict], texts: dict[str, str], bundle_sha: str, subj: dict | None = None,
                flows: tuple = FLOWS, run: dict | None = None) -> dict:
    """One graph from the merged per-passage outputs, sorted, with stable edge ids."""
    entities, edges = [], []
    for p in sorted(merged):
        m = merged[p]
        for k, e in m["entities"].items():
            entities.append({"passage": p, "name": k, "surface": e["surface"], "types": e["types"],
                             "flows": e["flows"]})
        for (s, pr, ob), r in m["relationships"].items():
            off = r.get("evidence_offsets") or {}
            span = ({k: off.get(k) for k in ("char_start", "char_end", "surface_start", "surface_end")}
                    if all(isinstance(off.get(k), int) for k in ("char_start", "char_end")) else None)
            sentence = r.get("evidence") or (texts[p][span["char_start"]:span["char_end"]] if span else "")
            edges.append({"id": _edge_id(p, s, pr, ob, span and span["char_start"]), "passage": p, "subject": s,
                          "predicate": pr, "object": ob, "sentence": sentence, "span": span, "flows": r["flows"],
                          **_edge_provenance(r)})
    entities.sort(key=lambda e: (e["passage"], e["name"]))
    edges.sort(key=lambda e: (e["passage"], e["subject"], e["predicate"], e["object"], e["id"]))
    run = run or {}
    return {"format": GRAPH_FORMAT, "content_sha256": None, "bundle_sha256": bundle_sha,
            "bundle_label": run.get("bundle_label"), "engine": run.get("engine"), "flows": list(flows),
            "flow_sha256": run.get("flow_sha256"),
            "passages": [{"name": p, "chars": len(texts[p]), "sha256": hashlib.sha256(texts[p].encode("utf-8"))
                          .hexdigest(), "subject": (subj or {}).get(p)} for p in sorted(texts)],
            "entities": entities, "edges": edges}


def stats(g: dict) -> dict:
    n = len(g["edges"])
    return {"passages": len(g["passages"]),
            "passages_with_title_subject": sum(1 for p in g["passages"] if (p.get("subject") or {}).get("mode")
                                               == "title"),
            "entities": len(g["entities"]),
            "distinct_entities": len({e["name"] for e in g["entities"]}),
            "relationships": n,
            "distinct_predicates": len({e["predicate"] for e in g["edges"]}),
            "edges_with_source_span": round(sum(1 for e in g["edges"] if e["span"]) / n, 3) if n else 0.0}


#: core's own matcher for "does the text write the subject?", run in kgspin-core's interpreter
PRECHECK = ("import json, sys\n"
            "from kgspin_core.flow.protagonist import Declaration, find_in_text\n"
            "items = json.load(open(sys.argv[1], encoding='utf-8'))\n"
            "print(json.dumps([i['doc'] for i in items if find_in_text(open(i['path'], encoding='utf-8').read(), "
            "Declaration(name=i['main_entity'], aliases=tuple(i['aliases'])).names)]))\n")


def _env(core: Path) -> dict:
    return {**os.environ, **ENV, "PYTHONPATH": os.pathsep.join(filter(None, [str(core / "src"),
                                                                            os.environ.get("PYTHONPATH")]))}


_ROMAN = re.compile(r"^M{0,4}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")   # written in capitals, as in "II"
_ORDINAL = re.compile(r"^(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|"
                      r"\d+(st|nd|rd|th))$")


def usable_alias(x: str) -> bool:
    """A surname alias is used only when it is an alphabetic token of at least 3 letters and not a numeral or an
    ordinal (so *Ramesses II* gets no alias "II")."""
    t = str(x).strip()
    return t.isalpha() and len(t) >= 3 and not (t.isupper() and _ROMAN.match(t)) and not _ORDINAL.match(t.lower())


def subjects(a, core: Path, passages: list[Path]) -> dict[str, dict]:
    """Each passage's subject: its title (``passages/protagonists.json``: the title without a trailing parenthetical,
    and a surname alias on person titles). A passage whose text writes neither the title nor its alias, by core's own
    ``find_in_text``, runs with no subject."""
    pf = a.passages_dir / "protagonists.json"
    if not pf.is_file():
        raise SystemExit(f"{pf}: not found. Every passages folder needs a protagonists.json naming each .txt file's "
                         'subject, e.g. {"item1.txt": {"main_entity": "Example Corp, Inc.", "aliases": []}}')
    prot = json.loads(pf.read_text(encoding="utf-8"))
    bad = [p.name for p in passages if not str((prot.get(p.name) or {}).get("main_entity") or "").strip()]
    if bad:
        raise SystemExit(f"{pf}: no subject entry (\"main_entity\") for {', '.join(bad)}; add one per .txt file, e.g. "
                         f'"{bad[0]}": {{"main_entity": "Example Corp, Inc.", "aliases": []}}')
    prot = {k: {**v, "aliases": [x for x in (v.get("aliases") or []) if usable_alias(x)]} for k, v in prot.items()}
    with tempfile.TemporaryDirectory(prefix="extract-demo-") as tmp:
        f = Path(tmp) / "items.json"
        f.write_text(json.dumps([{"doc": p.stem, "path": str(p), **prot[p.name]} for p in passages]), encoding="utf-8")
        r = subprocess.run([a.python, "-c", PRECHECK, str(f)], cwd=str(core), env=_env(core), capture_output=True,
                           text=True, check=False)
    if r.returncode != 0:
        raise SystemExit(f"the subject pre-check failed: {r.stderr[-1000:]}")
    found = set(json.loads(r.stdout.strip().splitlines()[-1]))
    return {p.name: ({**prot[p.name], "mode": "title"} if p.stem in found else {"mode": "no subject: title not in text"})
            for p in passages}


def _start(a, core: Path, bp: Path, flow: str, entries: list[dict], t: Path, tag: str) -> subprocess.Popen:
    """Start one runner process (one flow over the given passages); its outputs land in each entry's ``out``."""
    (t / f"docs{tag}.json").write_text(json.dumps(entries), encoding="utf-8")
    cmd = [a.python, str(core / RUNNER), "--docs", str(t / f"docs{tag}.json"), "--native", str(a.bundle_path),
           "--genre", str(a.genre_path), "--flow", flow, "--flow-dir", str(bp / FLOW_DIR),
           "--out", str(t / "core-out"), "--docs-results", str(t / f"results{tag}.json")]
    if (bp / FIELDS_DATA).is_dir():
        cmd += ["--relationship-fields-data", str(bp / FIELDS_DATA)]
    if a.allow_model_download:
        cmd.append("--allow-model-download")
    for opt in ("provider", "model", "upstream"):          # agentic flows only; absent = not passed
        if getattr(a, opt, None):
            cmd += [f"--{opt}", getattr(a, opt)]
    log = open(t / f"runner{tag}.log", "w")
    return subprocess.Popen(cmd, cwd=str(core), env=_env(core), stdout=log, stderr=subprocess.STDOUT)


def _out(t: Path, p: Path) -> Path:
    return t / "runs" / p.stem / f"{p.stem}-output.json"


def _wait(procs: dict, ts: dict, passages: list[Path], t0: float) -> None:
    """Wait for the runner processes, printing one line per passage per pipeline as each output lands."""
    seen: set = set()
    while True:
        for flow, t in ts.items():
            for p in passages:
                f = _out(t, p)
                if (flow, p.name) not in seen and f.is_file():
                    try:
                        o = json.loads(f.read_text(encoding="utf-8"))
                    except json.JSONDecodeError:
                        continue                                     # still being written
                    seen.add((flow, p.name))
                    note = "  (subject never seated: will run again with no subject)" if o.get("run_refused") else ""
                    print(f"  {time.time() - t0:6.1f}s  {flow:<15} {p.stem:<30} "
                          f"{len(o.get('admitted_entities') or []):>3} entities  "
                          f"{len(o.get('relationships') or []):>3} relationships{note}", flush=True)
        if all(pr.poll() is not None for pr in procs.values()):
            break
        time.sleep(0.25)
    for flow, pr in procs.items():
        if pr.returncode not in (0, 4):   # 4: a passage's subject never seated (handled by the caller)
            log = max(ts[flow].glob("runner*.log"), key=lambda f: f.stat().st_mtime)
            sys.stderr.write(log.read_text(encoding="utf-8", errors="replace")[-3000:])
            raise SystemExit(f"the runner exited {pr.returncode} ({flow})")


def run_flows(a, core: Path, bp: Path, flows: tuple, passages: list[Path], subj: dict[str, dict],
              t0: float) -> dict[str, dict[str, dict]]:
    """Every flow over every passage, the flows IN PARALLEL (one runner process each), each passage with its
    subject. A passage core refuses because its subject never seated is run again with no subject (the fallback).
    Returns ``{flow: {passage name: runner output}}``; ``subj`` records, per passage, which flows fell back."""
    ts = {f: Path(tempfile.mkdtemp(prefix=f"extract-demo-{f}-")) for f in flows}
    try:
        procs = {}
        for flow in flows:
            entries = []
            for p in passages:
                d = ts[flow] / "runs" / p.stem
                d.mkdir(parents=True)
                e = {"doc": p.stem, "path": str(p), "out": str(d)}
                s = subj[p.name]
                if s["mode"] == "title":
                    e["main_entity"] = s["main_entity"]
                    if s["aliases"]:
                        e["main_entity_alias"] = list(s["aliases"])
                else:
                    e["no_protagonist"] = True
                entries.append(e)
            procs[flow] = _start(a, core, bp, flow, entries, ts[flow], "")
        print(f"loading models and running {' + '.join(flows)} on {len(passages)} passages "
              f"({'in parallel' if len(flows) > 1 else 'one pipeline'}) ...", flush=True)
        _wait(procs, ts, passages, t0)
        again = {}
        for flow in flows:
            refused = [p for p in passages if json.loads(_out(ts[flow], p).read_text(encoding="utf-8"))
                       .get("run_refused")]
            for p in refused:
                _out(ts[flow], p).unlink()
                subj[p.name].setdefault("fell_back_in", []).append(flow)
            if refused:
                again[flow] = _start(a, core, bp, flow, [{"doc": p.stem, "path": str(p),
                                                          "out": str(ts[flow] / "runs" / p.stem),
                                                          "no_protagonist": True} for p in refused], ts[flow], "-2")
        if again:
            _wait(again, {f: ts[f] for f in again}, passages, t0)
        outs = {}
        for flow in flows:
            outs[flow] = {}
            for p in passages:
                if not _out(ts[flow], p).is_file():
                    raise SystemExit(f"no output for {p.name} ({flow})")
                outs[flow][p.name] = json.loads(_out(ts[flow], p).read_text(encoding="utf-8"))
                if outs[flow][p.name].get("run_refused"):
                    raise SystemExit(f"{p.name} is still refused after the fallback ({flow})")
        return outs
    finally:
        for t in ts.values():
            shutil.rmtree(t, ignore_errors=True)


def llm_precheck(a, core: Path) -> None:
    """For an agentic flow: the provider and the model are named (the engine picks neither), the provider's client
    package is installed in ``--python`` and its key is set, so a run never ends in an empty graph for want of one.
    Nothing is called."""
    if not a.provider or not a.model:
        raise SystemExit(f"--flow {a.flow} calls an LLM: name it with --provider ({', '.join(PROVIDERS)}) and --model "
                         "(the provider's model id); see docs/agentic-runs.md")
    if a.provider not in PROVIDERS:
        raise SystemExit(f"--provider {a.provider}: one of {', '.join(PROVIDERS)}")
    module, extra, keys = PROVIDERS[a.provider]
    if not any(os.environ.get(k) for k in keys):
        raise SystemExit(f"--provider {a.provider}: set {' or '.join(keys)} (see docs/agentic-runs.md)")
    r = subprocess.run([a.python, "-c", f"import {module}"], cwd=str(core), env=_env(core), capture_output=True,
                       text=True, check=False)
    if r.returncode != 0:
        raise SystemExit(f"--provider {a.provider} needs its client package in {a.python}: in kgspin-core, "
                         f"run `uv sync --extra {extra}` (see docs/agentic-runs.md)")


def cmd_extract(a) -> int:
    t0 = time.time()
    core = Path(a.core).resolve()
    bp = Path(a.blueprint).resolve()
    a.bundle_path = Path(a.bundle).resolve() if a.bundle else bp / BUNDLE
    a.genre_path = Path(a.genre).resolve() if a.genre else bp / GENRE
    a.passages_dir = Path(a.passages).resolve() if a.passages else HERE / "passages"
    flows = FLOWS if a.flow == "both" else (a.flow,)
    agentic = a.flow in AGENTIC_FLOWS
    if not agentic and any(getattr(a, o, None) for o in ("provider", "model", "upstream")):
        raise SystemExit("--provider, --model and --upstream apply to the agentic flows only "
                         f"({', '.join(AGENTIC_FLOWS)})")
    for p in (core / RUNNER, a.bundle_path, a.genre_path, *(bp / FLOW_DIR / f"{f}.FLOW.yaml" for f in flows)):
        if not p.is_file():
            raise SystemExit(f"not found: {p} (pass --core / --blueprint / --bundle)")
    if agentic:
        llm_precheck(a, core)
    passages = sorted(a.passages_dir.glob("*.txt"))
    texts = {p.name: p.read_text(encoding="utf-8") for p in passages}
    subj = subjects(a, core, passages)
    per_flow = run_flows(a, core, bp, flows, passages, subj, t0)
    merged = {p.name: merge_passage([(f, per_flow[f][p.name]) for f in flows]) for p in passages}
    first = per_flow[flows[0]][passages[0].name]
    run = {"engine": engine_record(core), "bundle_label": first.get("bundle"),
           "flow_sha256": {f: sorted({o.get("flow_sha256") for o in per_flow[f].values()}) for f in flows}}
    graph = build_graph(merged, texts, hashlib.sha256(a.bundle_path.read_bytes()).hexdigest(), subj, flows, run)
    if agentic:   # what was asked of the LLM (the runner's ledger records what served it); not in the hash
        graph["llm_request"] = {o: getattr(a, o, None) for o in ("provider", "model", "upstream")}
    graph["content_sha256"] = content_hash(graph)       # the field sits outside what it hashes
    out = Path(a.out)
    out.write_text(json.dumps(graph, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"graph   {out}")
    print(f"sha256  {graph['content_sha256']}")
    for k, v in stats(graph).items():
        print(f"{k:<30}{v}")
    print(f"{'wall_s':<30}{time.time() - t0:.1f}")
    return 0


# ------------------------------------------------------------------------------------------------ score
def score(g: dict, gold: list[dict]) -> dict:
    """Full-triple match: a gold fact is found when an edge of the same passage has the same subject, predicate and
    object (each compared after ``norm``). Precision is over the edges of the passages gold.json covers."""
    key = lambda p, s, pr, o: (p, norm(s), pr, norm(o))
    gk = {key(f["passage"], f["subject"], f["predicate"], f["object"]) for f in gold}
    covered = {f["passage"] for f in gold}
    ek = {key(e["passage"], e["subject"], e["predicate"], e["object"]) for e in g["edges"] if e["passage"] in covered}
    tp = len(gk & ek)
    p = tp / len(ek) if ek else 0.0
    r = tp / len(gk) if gk else 0.0
    return {"gold_facts": len(gk), "edges_scored": len(ek), "matched": tp, "precision": round(p, 3),
            "recall": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0}


EXHAUSTIVE = HERE / "gold-exhaustive.json"


def score_exhaustive(g: dict, ex: dict) -> dict:
    """Against the exhaustive gold (the in-schema facts of these passages and a verdict on each extracted edge, by edge
    id; written by an AI reader, 23 edges and 3 facts checked by a person: see gold-exhaustive-NOTE.md):
    precision = true / (true + false) over judged edges (ambiguous ones excluded); recall = gold facts recovered by a
    true edge / gold facts. An edge of this graph with no verdict is counted as unjudged."""
    verdict = {e["edge_id"]: e for e in ex["edges"]}
    ids = [e["id"] for e in g["edges"]]
    judged = [verdict[i] for i in ids if i in verdict]
    tp = sum(1 for v in judged if v["verdict"] == "true")
    fp = sum(1 for v in judged if v["verdict"] == "false")
    found = {v["gold_fact"] for v in judged if v["verdict"] == "true" and v.get("gold_fact")}
    n = len(ex["gold"])
    p = tp / (tp + fp) if tp + fp else 0.0
    r = len(found) / n if n else 0.0
    return {"gold_facts": n, "edges": len(ids), "edges_true": tp, "edges_false": fp,
            "edges_ambiguous": sum(1 for v in judged if v["verdict"] == "ambiguous"),
            "edges_unjudged": len(ids) - len(judged), "gold_recovered": len(found),
            "precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0}


def cmd_score(a) -> int:
    """With gold-exhaustive.json (every edge judged; see its NOTE): precision, recall and F1. Otherwise recall
    only against the sampled gold.json: against a sample, precision measures the sample's sparseness, not the
    extraction. With ``--gold KEY``: against that answer key instead (``score_key``)."""
    if getattr(a, "gold", None):
        return cmd_score_key(a)
    g = load(a.graph)
    print(f"score: {IN_SAMPLE}; passages and gold facts are from the 2WikiMultihopQA training split")
    if EXHAUSTIVE.is_file():
        print("gold: gold-exhaustive.json, written by an AI reader with the edges in view; 23 verdicts checked by a person")
        ex = json.loads(EXHAUSTIVE.read_text(encoding="utf-8"))
        rows = score_exhaustive(g, ex)
    else:
        print("gold: gold.json is a random SAMPLE of the true facts, so only recall is meaningful")
        full = score(g, json.loads((HERE / "gold.json").read_text(encoding="utf-8"))["facts"])
        rows = {k: full[k] for k in ("gold_facts", "matched", "recall")}
    for k, v in rows.items():
        print(f"{k:<16}{v}" + (f"   {IN_SAMPLE}" if k in ("precision", "recall", "f1") else ""))
    if EXHAUSTIVE.is_file() and rows["edges_unjudged"]:
        score_unjudged(g, ex, rows["edges_unjudged"])
    return 0


def score_unjudged(g: dict, ex: dict, unjudged: int) -> None:
    """A graph whose edges the exhaustive gold never judged (another flow's, an agentic run's, an edited bundle's):
    the verdicts above cover only its judged edges, so also score it by triple against the gold FACTS, the same
    full-triple match as ``score`` (each end compared after ``norm``; same passage). Printed below the default rows,
    which stay as they are."""
    full = score(g, ex["gold"])
    print(f"\nnote: {unjudged} of this graph's {len(g['edges'])} edges carry no verdict in gold-exhaustive.json (it "
          "judged the earlier graph's edges), so the rows above undercount; scored by triple against its "
          f"{full['gold_facts']} gold facts instead:")
    for k in ("gold_facts", "edges_scored", "matched", "precision", "recall", "f1"):
        print(f"{'triple_' + k:<22}{full[k]}" + (f"   {IN_SAMPLE}" if k in ("precision", "recall", "f1") else ""))
    print("note: by triple, a true edge the 49 facts do not list counts against precision (a lower bound)")


# ------------------------------------------------------------------------------------------------ score --gold
# An answer key for your own documents (see docs/answer-key-format.md). Its matching rule is plainer than the demo's
# own score above, and it is kept apart from it: the demo's default score never reads this code.
_KEY_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def key_fold(s: object) -> str:
    """The key's matching rule for a name: lower-cased, every run of characters other than a-z and 0-9 one space."""
    return _KEY_NON_ALNUM.sub(" ", str(s).lower()).strip()


def load_key(path: str | Path) -> dict:
    """An answer key: ``answer-key.json`` (``{filing: [fact, ...]}``) plus, read from beside it, ``filings.json`` (each
    filing's accession, ticker and the filer's own names) and ``evidence.json`` (each fact's quoted passage, by id).
    Returns ``{"facts": {filing: [fact]}, "filings": [record], "evidence": {id: text}}``."""
    path = Path(path)

    def read(p: Path, required: bool):
        if not p.is_file():
            if required:
                raise SystemExit(f"{p}: not found")
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            raise SystemExit(f"{p}: not valid JSON ({e})")

    facts = read(path, True)
    if not isinstance(facts, dict) or not all(isinstance(v, list) for v in facts.values()):
        raise SystemExit(f"{path}: an answer key is a JSON object of filing -> list of facts "
                         "(see docs/answer-key-format.md)")
    for filing, rows in facts.items():
        for i, f in enumerate(rows):
            missing = [k for k in ("subject", "predicate", "object") if not str(f.get(k) or "").strip()]
            if missing:
                raise SystemExit(f"{path}: {filing} fact {i + 1} has no {', '.join(missing)}")
    filings = read(path.parent / "filings.json", False) or []
    ev = read(path.parent / "evidence.json", False) or {}
    evidence = {k: (v.get("text", "") if isinstance(v, dict) else str(v)) for k, v in ev.items()}
    return {"facts": facts, "filings": filings, "evidence": evidence}


def key_filing(key: dict, name: str | None) -> str:
    """The key's filing id for ``name`` (its id, accession or ticker; case ignored). With no name, the key's only
    filing."""
    ids = list(key["facts"])
    if name is None:
        if len(ids) == 1:
            return ids[0]
        tick = {r.get("accession"): r.get("ticker") for r in key["filings"]}
        raise SystemExit(f"the key covers {len(ids)} filings; name the one this graph is with --filing "
                         f"({', '.join(tick.get(i) or i for i in ids)})")
    for r in key["filings"]:
        if name.lower() in {str(r.get(k) or "").lower() for k in ("accession", "ticker")} and r.get("accession") in ids:
            return r["accession"]
    if name in ids:
        return name
    raise SystemExit(f"--filing {name}: not in the key")


def score_key(g: dict, key: dict, filing: str) -> dict:
    """Score a graph of ONE filing against the answer key's facts for it, by the rule the key was built for:

    * names are compared after ``key_fold``, exactly (not "contains");
    * a fact's subject matches its name or any of its aliases, and when the key marks the subject as the filer
      (``subject_is_filer``) any of the filer's own names from ``filings.json``; the object likewise;
    * ``right``: facts with an edge of the same predicate joining a subject name and an object name, either direction;
    * ``pairs``: facts with such an edge of any predicate;
    * every edge of the graph counts, whatever passage or sentence it came from (per filing, not per sentence).
    A ``known_issue`` code flags a fact; it is counted like any other and listed.
    ``precision``: edges matching a fact / edges whose predicate the key uses; a LOWER BOUND against a key that does
    not list every true fact."""
    facts = key["facts"][filing]
    rec = next((r for r in key["filings"] if r.get("accession") == filing), {})
    filer = {key_fold(x) for x in [rec.get("company"), *(rec.get("filer_names") or [])] if x}

    def names(f, side):
        out = {key_fold(x) for x in [f[side], *(f.get(f"{side}_aliases") or [])]}
        if side == "subject" and f.get("subject_is_filer"):
            out |= filer
        return out - {""}

    ends = [(key_fold(e["subject"]), key_fold(e["object"]), e) for e in g["edges"]]
    right, pairs, matched = [], [], set()
    for f in facts:
        s, o = names(f, "subject"), names(f, "object")
        hits = [e for a, b, e in ends if (a in s and b in o) or (a in o and b in s)]
        same = [e for e in hits if e["predicate"] == f["predicate"]]
        matched |= {e["id"] for e in same}
        if same:
            right.append(f)
        if hits:
            pairs.append(f)
    preds = {f["predicate"] for f in facts}
    scored = [e for e in g["edges"] if e["predicate"] in preds]
    tp = sum(1 for e in scored if e["id"] in matched)
    n = len(facts)
    p = tp / len(scored) if scored else 0.0
    r = len(right) / n if n else 0.0
    return {"filing": filing, "ticker": rec.get("ticker"), "facts": n, "right": len(right), "pairs": len(pairs),
            "edges": len(g["edges"]), "edges_scored": len(scored), "edges_matching": tp,
            "precision": round(p, 3), "recall": round(r, 3), "f1": round(2 * p * r / (p + r), 3) if p + r else 0.0,
            "missed": [f for f in facts if not any(f is x for x in right)],
            "no_fact": [e for e in scored if e["id"] not in matched],
            "flagged": sum(1 for f in facts if f.get("known_issue"))}


def cmd_score_key(a) -> int:
    g, key = load(a.graph), load_key(a.gold)
    s = score_key(g, key, key_filing(key, a.filing))
    ev = key["evidence"]
    label = f"{s['ticker']} {s['filing']}" if s["ticker"] else s["filing"]
    print(f"score: {a.graph} against the answer key {a.gold}, filing {label}")
    print(f"right relations  {s['right']} of {s['facts']}   (recall {s['recall']})")
    print(f"pairs found      {s['pairs']} of {s['facts']}   (the two names joined by an edge of any relation)")
    print(f"precision        {s['precision']}   ({s['edges_matching']} of {s['edges_scored']} edges of the key's "
          f"relations match a fact)")
    print(f"f1               {s['f1']}")
    print("note: precision against a key that does not list every true fact is a LOWER BOUND: an edge with no fact "
          "may still be right")
    if s["flagged"]:
        print(f"note: {s['flagged']} of the {s['facts']} facts carry a known-issue code (answer-keys/README.md); "
              "they are counted like the others")
    print(f"\nmissed facts ({len(s['missed'])}):")
    for f in s["missed"]:
        print(f"  - {f['subject']} --{f['predicate']}--> {f['object']}"
              + (f"   [known issue: {f['known_issue']}]" if f.get("known_issue") else ""))
        if ev.get(f.get("evidence_id")):
            print(f"      {ev[f['evidence_id']]}")
    print(f"\nedges with no fact ({len(s['no_fact'])}):")
    for e in s["no_fact"]:
        print(f"  ? [{e['id']}] {e['subject']} --{e['predicate']}--> {e['object']}   ({e['passage']})")
        print(f"      {e['sentence']}")
    return 0


# ------------------------------------------------------------------------------------------------ resolve
# A post-extract step: every entity that resolves to a canonical record keeps its RAW surface and gains its CANONICAL
# identity. Matching is kgspin-loom's snapping engine as shipped: EXACT match after loom's normalisation, fuzzy OFF,
# and a record of the same entity type only. Demo code today (see the README's ROADMAP note).
RECORDS_FORMAT = "deterministic-extract-demo-records/1"
#: the type of a title whose parenthetical names it (``"The Adventurer (magazine)"``); other titles take the type
#: their own passage gave them. Values are entity types of the shipped bundle.
PAREN_TYPE = {"film": "WORK_OF_ART", "magazine": "WORK_OF_ART", "novel": "WORK_OF_ART", "album": "WORK_OF_ART",
              "song": "WORK_OF_ART", "play": "WORK_OF_ART", "book": "WORK_OF_ART", "band": "ORG",
              "company": "ORG"}
_PAREN = re.compile(r"^(.*?)\s*\(([^()]*)\)\s*$")


def _record_id(type_: str, name: str) -> str:
    return hashlib.sha256(f"{type_}|{name}".encode()).hexdigest()[:16]


def make_records(g: dict, titles: dict[str, str]) -> dict:
    """Canonical records from the passages' titles: canonical name = the title without a trailing parenthetical; type =
    the parenthetical's type when PAREN_TYPE knows it, else the type(s) the title got in its own passage. The full
    title, when it differs, is kept as an alias. A title the passage did not extract and whose parenthetical is
    unknown gets no record (listed under ``skipped``)."""
    records, skipped = [], []
    for passage, title in sorted(titles.items()):
        m = _PAREN.match(title)
        name, paren = (m.group(1), m.group(2).strip().lower()) if m else (title, "")
        if paren in PAREN_TYPE:
            types, how = [PAREN_TYPE[paren]], f"parenthetical ({paren})"
        else:
            own = next((e for e in g["entities"] if e["passage"] == passage and e["name"] == norm(name)), None)
            types = [t for t in (own or {}).get("types", []) if t]
            how = "typed in its own passage"
        if not types:
            skipped.append({"passage": passage, "title": title, "why": "not extracted in its passage, no known "
                                                                       "parenthetical"})
            continue
        for t in types:
            records.append({"id": _record_id(t, name), "type": t, "name": name,
                            "aliases": [title] if title != name else [], "source": {"passage": passage,
                                                                                     "type_from": how}})
    return {"format": RECORDS_FORMAT, "records": records, "skipped": skipped}


def cmd_make_records(a) -> int:
    g = load(a.graph)
    titles = json.loads((HERE / "passages" / "titles.json").read_text(encoding="utf-8"))
    feed = make_records(g, titles)
    Path(a.out).write_text(json.dumps(feed, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"records {a.out}: {len(feed['records'])} records, {len(feed['skipped'])} titles skipped")
    for s in feed["skipped"]:
        print(f"  skipped {s['title']!r}: {s['why']}")
    return 0


def _loom(src: str | None):
    """kgspin-loom's snapping engine, imported (never re-implemented). ``src``: a kgspin-loom ``src`` folder to use
    when loom is not installed in this interpreter."""
    if src:
        sys.path.insert(0, str(Path(src).resolve()))
    try:
        from kgspin_loom.snapping.candidates import InMemoryCandidateProvider
        from kgspin_loom.snapping.config import SnapConfig
        from kgspin_loom.snapping.engine import SnappingEngine
        from kgspin_loom.snapping.models.resolution import MasterCandidate
        from kgspin_loom.snapping.type_policy import TypeClass, TypeCompatibilityPolicy
    except ImportError as e:
        raise SystemExit(f"resolve needs kgspin-loom ({e}); pass --loom <kgspin-loom>/src") from e
    return InMemoryCandidateProvider, SnapConfig, SnappingEngine, MasterCandidate, TypeClass, TypeCompatibilityPolicy


def resolve(g: dict, feed: dict, loom_src: str | None = None) -> dict:
    """The graph with every entity's ``raw`` surface and, when one record matches, its ``canonical`` identity
    ``{id, name, type, rule, evidence}``; every edge keeps its raw ends and gains ``subject_canonical`` /
    ``object_canonical``. A node with several type labels is proposed once per label; it is canonical only when every
    label that matches points at the same record (two different records: left uncanonical, ``conflict`` recorded)."""
    Provider, SnapConfig, Engine, Master, TypeClass, Policy = _loom(loom_src)
    recs = feed["records"]
    masters = [Master(canonical_id=r["id"], master_type=r["type"], canonical_surface=r["name"],
                      exact_keys=[(r["name"], "name")] + [(x, "strong_alias") for x in r.get("aliases", [])],
                      search_terms=[r["name"], *r.get("aliases", [])]) for r in recs]
    # same type only: one class per type, whose only snap target is that type (loom's injected type policy)
    types = sorted({r["type"] for r in recs} | {t for e in g["entities"] for t in e["types"] if t})
    policy = Policy(classes=tuple(TypeClass(name=t, members=frozenset({t.strip().upper()}),
                                            master_types=frozenset({t})) for t in types))
    engine = Engine(Provider(masters, policy=policy), config=SnapConfig(enable_fuzzy=False))
    by_id = {r["id"]: r for r in recs}
    out = json.loads(json.dumps(g))
    ends: dict[tuple[str, str], dict | None] = {}
    for e in out["entities"]:
        hits = [(t, engine.propose(e["surface"], surface_type=t)) for t in e["types"] if t]
        hits = [(t, r) for t, r in hits if r.canonical_id]
        ids = sorted({r.canonical_id for _, r in hits})
        e["raw"] = e["surface"]
        e["canonical"] = None
        if len(ids) == 1:
            t, r = hits[0]
            e["canonical"] = {"id": r.canonical_id, "name": r.canonical_surface, "type": r.canonical_master_type,
                             "rule": r.snap_method, "evidence": {
                                 "surface": r.surface, "surface_type": t, "confidence": r.snap_confidence,
                                 "record_source": by_id[r.canonical_id].get("source"), "loom_reason": r.reason}}
        elif len(ids) > 1:
            e["conflict"] = ids
        ends[(e["passage"], e["name"])] = e["canonical"] and {k: e["canonical"][k] for k in ("id", "name")}
    for ed in out["edges"]:
        ed["subject_canonical"] = ends.get((ed["passage"], ed["subject"]))
        ed["object_canonical"] = ends.get((ed["passage"], ed["object"]))
    out["resolve"] = {"records_sha256": hashlib.sha256(json.dumps(feed, sort_keys=True).encode()).hexdigest(),
                      "records": len(recs), "matcher": "kgspin-loom SnappingEngine, exact (normalised), fuzzy off, "
                                                       "same entity type only"}
    return out


def resolve_stats(g: dict) -> dict:
    m = [e for e in g["entities"] if e.get("canonical")]
    passages_of: dict[str, set] = {}
    for e in m:
        passages_of.setdefault(e["canonical"]["id"], set()).add(e["passage"])
    nodes_before = {e["name"] for e in g["entities"]}
    nodes_after = {e["canonical"]["id"] if e.get("canonical") else e["name"] for e in g["entities"]}
    return {"entities_resolved": len(m),
            "nodes_merged_across_passages": sum(1 for v in passages_of.values() if len(v) > 1),
            "distinct_nodes_raw_to_canonical": f"{len(nodes_before)} -> {len(nodes_after)}",
            "entities_in_conflict": sum(1 for e in g["entities"] if e.get("conflict"))}


def cmd_resolve(a) -> int:
    g = load(a.graph)
    feed = json.loads(Path(a.records).read_text(encoding="utf-8"))
    if feed.get("format") != RECORDS_FORMAT:
        raise SystemExit(f"{a.records}: not an extract-demo records file (run make-records)")
    c = resolve(g, feed, a.loom)
    Path(a.out).write_text(json.dumps(c, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"graph   {a.out}")
    print(f"sha256  {content_hash(c)}")
    for k, v in {**stats(c), **resolve_stats(c)}.items():
        print(f"{k:<32}{v}")
    return 0


def _end(e: dict, side: str) -> str:
    m = e.get(f"{side}_canonical")
    return e[side] + (f" => {m['name']} [{m['id']}]" if m else "")


# ------------------------------------------------------------------------------------------------ diff / show
def cmd_diff(a) -> int:
    ga, gb = load(a.a), load(a.b)
    k = lambda e: (e["passage"], e["subject"], e["predicate"], e["object"])
    ka, kb = {k(e): e for e in ga["edges"]}, {k(e): e for e in gb["edges"]}
    added, removed = sorted(set(kb) - set(ka)), sorted(set(ka) - set(kb))
    for sign, keys, src in (("+", added, kb), ("-", removed, ka)):
        for x in keys:
            e = src[x]
            print(f"{sign} [{e['id']}] {_end(e, 'subject')} --{e['predicate']}--> {_end(e, 'object')}"
                  f"   ({e['passage']})")
            print(f"      {e['sentence']}")
    same = sorted(set(ka) & set(kb))
    for x in same:  # same raw edge, canonical ends changed (e.g. a graph against its resolved copy)
        ea, eb = ka[x], kb[x]
        if any(ea.get(f"{s}_canonical") != eb.get(f"{s}_canonical") for s in ("subject", "object")):
            print(f"~ [{eb['id']}] {_end(ea, 'subject')} --{ea['predicate']}--> {_end(ea, 'object')}")
            print(f"      now {_end(eb, 'subject')} --{eb['predicate']}--> {_end(eb, 'object')}")
    recanonical = sum(1 for x in same if any(ka[x].get(f"{s}_canonical") != kb[x].get(f"{s}_canonical")
                                            for s in ("subject", "object")))
    moved = [x for x in same if ka[x].get("sentence") != kb[x].get("sentence")]
    if getattr(a, "all", False):   # --all: the unchanged edges too; "~ sentence changed" when B found it elsewhere
        for x in same:
            e = kb[x]
            print(f"= [{e['id']}] {e['subject']} --{e['predicate']}--> {e['object']}   ({e['passage']})")
            print(f"      {e['sentence']}")
            if x in moved:
                print(f"      ~ sentence changed; was: {ka[x].get('sentence')}")
    if getattr(a, "json", None):   # --json OUT: the same three lists, for a script
        row = lambda e: {k: e.get(k) for k in ("id", "passage", "subject", "predicate", "object", "sentence")}
        Path(a.json).write_text(json.dumps(
            {"a": a.a, "b": a.b, "added": [row(kb[x]) for x in added], "removed": [row(ka[x]) for x in removed],
             "unchanged": [{**row(kb[x]), **({"sentence_before": ka[x].get("sentence")} if x in moved else {})}
                           for x in same]}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(added)} added, {len(removed)} removed, {len(same)} unchanged"
          + (f" ({recanonical} with canonical ends changed)" if recanonical else "")
          + (f" ({len(moved)} with the sentence changed)" if getattr(a, "all", False) and moved else ""))
    if getattr(a, "json", None):
        print(f"written {a.json}")
    return 0


def cmd_compare(a) -> int:
    """Both graphs' hashes (recomputed from their content), "identical" or not, then the edges added and removed."""
    ga, gb = load(a.a), load(a.b)
    ha, hb = content_hash(ga), content_hash(gb)
    print(f"{a.a:<24} sha256 {ha}")
    print(f"{a.b:<24} sha256 {hb}")
    print("IDENTICAL: same passages, entities and edges" if ha == hb else "DIFFERENT:")
    if ha != hb:
        return cmd_diff(argparse.Namespace(a=a.a, b=a.b))
    return 0


def mark(e: dict, folder: Path = HERE / "passages") -> str:
    """The edge's sentence with its span between [[ ]] (offsets are into the passage, read from ``folder``)."""
    sp = e.get("span")
    if not sp:
        return e["sentence"] + "   (no source span)"
    text = (folder / e["passage"]).read_text(encoding="utf-8")
    cs, ce = sp["char_start"], sp["char_end"]
    ss, se = sp.get("surface_start"), sp.get("surface_end")
    if isinstance(ss, int) and isinstance(se, int) and 0 <= ss <= se <= ce - cs:   # offsets within the sentence
        ss, se = cs + ss, cs + se
        return text[cs:ss] + "[[" + text[ss:se] + "]]" + text[se:ce]
    return "[[" + text[cs:ce] + "]]"


def cmd_show(a) -> int:
    g = load(a.graph)
    e = next((x for x in g["edges"] if x["id"] == a.id), None)
    if e is None:
        raise SystemExit(f"no edge {a.id}")
    print(f"edge      {e['id']}")
    print(f"passage   {e['passage']}")
    print(f"triple    {e['subject']} --{e['predicate']}--> {e['object']}   (raw, as extracted)")
    if "subject_canonical" in e:
        print(f"canonical  {_end(e, 'subject')} --{e['predicate']}--> {_end(e, 'object')}")
        for side in ("subject", "object"):
            n = next((x for x in g["entities"] if x["passage"] == e["passage"] and x["name"] == e[side]), None)
            if n and n.get("canonical"):
                mm = n["canonical"]
                print(f"  {side:<8}{n['raw']!r} -> {mm['name']!r} {mm['type']} rule={mm['rule']} "
                      f"evidence={json.dumps(mm['evidence'], ensure_ascii=False)}")
    for f in e.get("fields") or []:                        # e.g. a tense: the fact may be over, or still to come
        print(f"field     {f['field']} = {json.dumps(f['value'], ensure_ascii=False)}   (from {f['raw']!r})")
    print(f"span      {e['span']}")
    print(f"sentence  {mark(e, Path(a.passages).resolve() if a.passages else HERE / 'passages')}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("extract", help="build the graph from passages/ and print its hash and stats")
    x.add_argument("--out", default="graph.json")
    x.add_argument("--core", default=str(HERE.parents[1] / "kgspin-core"),
                   help="kgspin-core checkout (default next to kgspin-examples: ../../kgspin-core)")
    x.add_argument("--blueprint", default=str(HERE.parents[1] / "kgspin-blueprint"),
                   help="kgspin-blueprint checkout (default next to kgspin-examples: ../../kgspin-blueprint)")
    x.add_argument("--python", default=sys.executable, help="the interpreter with kgspin-core installed")
    x.add_argument("--flow", default=DEFAULT_FLOW, choices=(*FLOWS, "both", *OTHER_FLOWS, *AGENTIC_FLOWS),
                   help=f"the pipeline: {DEFAULT_FLOW} (the two deep flows merged per passage; the default) or one "
                        "flow alone; the agentic flows call an LLM (docs/choosing-a-pipeline.md)")
    x.add_argument("--bundle", default=None, help=f"the compiled bundle (default <blueprint>/{BUNDLE})")
    x.add_argument("--genre", default=None, help=f"the document type's genre file (default <blueprint>/{GENRE})")
    x.add_argument("--passages", default=None,
                   help="a folder of .txt passages with their protagonists.json (default this demo's passages/)")
    x.add_argument("--provider", default=None, help="agentic flows, required: the LLM provider (openrouter, gemini, "
                   "anthropic)")
    x.add_argument("--model", default=None, help="agentic flows, required: the provider's model id")
    x.add_argument("--upstream", default=None, help="agentic flows on openrouter: pin the host that serves the model")
    x.add_argument("--allow-model-download", action="store_true",
                   help="let the runner download the models on first use (third-party weights)")
    s = sub.add_parser("score", help="precision, recall and F1 against gold-exhaustive.json (recall only against "
                       "the sampled gold.json when gold-exhaustive.json is absent)")
    s.add_argument("graph", nargs="?", default="graph.json")
    s.add_argument("--gold", default=None, help="score against this answer key instead (docs/answer-key-format.md)")
    s.add_argument("--filing", default=None, help="with --gold: the filing this graph is (its ticker or accession), when the key covers several")
    d = sub.add_parser("diff", help="edges added and removed between two graphs")
    d.add_argument("a")
    d.add_argument("b")
    d.add_argument("--all", action="store_true", help="list the unchanged edges too, and flag a changed sentence")
    d.add_argument("--json", default=None, metavar="OUT", help="also write added / removed / unchanged to OUT as JSON")
    cp = sub.add_parser("compare", help="two graphs: both hashes, identical or not, and the edges that differ")
    cp.add_argument("a")
    cp.add_argument("b")
    e = sub.add_parser("show-edge", help="one edge with its sentence and the span marked")
    e.add_argument("id")
    e.add_argument("graph", nargs="?", default="graph.json")
    e.add_argument("--passages", default=None,
                   help="the folder the graph's passages came from (default this demo's passages/)")
    f = sub.add_parser("make-records", help="canonical records from the passages' titles (passages/titles.json)")
    f.add_argument("graph", nargs="?", default="graph.json")
    f.add_argument("--out", default="records.json")
    c = sub.add_parser("resolve", help="raw + canonical identity for every entity that resolves to a canonical record (kgspin-loom)")
    c.add_argument("graph", nargs="?", default="graph.json")
    c.add_argument("--records", default="records.json")
    c.add_argument("--out", default="graph.resolved.json")
    c.add_argument("--loom", default=None, help="a kgspin-loom src folder, if loom is not installed")
    a = ap.parse_args(argv)
    return {"extract": cmd_extract, "score": cmd_score, "diff": cmd_diff, "show-edge": cmd_show,
            "make-records": cmd_make_records, "compare": cmd_compare, "resolve": cmd_resolve}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
