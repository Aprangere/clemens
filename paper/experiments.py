"""Experiments for the report. Run from the repository root:
    python paper/experiments.py retrieval          # scores for the current settings
    python paper/experiments.py closedbook|rag     # answers, saved to paper/results/
Add "test" as a second argument to use the test set (app/eval/test.json) instead of
the development set (app/eval/benchmark.json).
Settings are changed with environment variables (RERANK_MODEL="", CHILD_SIZE=0).
Generation is greedy (no sampling), so no random seed is involved.
"""
import json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.stdout.reconfigure(encoding="utf-8")
OUT = ROOT / "paper" / "results"
OUT.mkdir(exist_ok=True)
SPLIT = sys.argv[2] if len(sys.argv) > 2 else "dev"
SUFFIX = "" if SPLIT == "dev" else f"_{SPLIT}"
FILE = {"dev": "benchmark", "test": "test"}[SPLIT]
items = json.loads((ROOT / f"app/eval/{FILE}.json").read_text(encoding="utf-8"))

import config, llm
from evaluate import score

CLOSED = ("Tu es ClemENS, le chatbot administratif de l'ENS (École Normale Supérieure – PSL, Paris). "
          "Réponds dans la langue de la question, de manière claire et concise. "
          "Si tu n'as pas l'information, dis-le clairement.")


def save(name, data):
    (OUT / f"{name}{SUFFIX}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


if sys.argv[1] == "retrieval":
    from retrieval import retrieve
    answerable = [i for i in items if i.get("answerable", True)]
    retrieve("ENS", top_n=10)
    res = score(answerable, lambda q: [(n.node.metadata.get("source", ""), n.node.get_content()) for n in retrieve(q, top_n=10)])
    res.update(rerank=config.RERANK_MODEL, child_size=config.CHILD_SIZE)
    name = f"retrieval_rerank{int(bool(config.RERANK_MODEL))}_child{config.CHILD_SIZE}"
    save(name, res)
    print(name, {k: v for k, v in res.items() if k != "ranks"})
else:
    import torch
    mode = sys.argv[1]
    t0 = time.perf_counter()
    if mode == "rag":
        from rag import get_query_engine
        engine = get_query_engine()
        ask = lambda q: engine.query(q).text
    else:
        llm.load()
        ask = lambda q: llm.generate([{"role": "system", "content": CLOSED}, {"role": "user", "content": q}])
    load = time.perf_counter() - t0
    out = []
    for item in items:
        t = time.perf_counter()
        reply = ask(item["question"])
        out.append({"question": item["question"], "reply": reply, "seconds": time.perf_counter() - t})
    save(f"answers_{mode}", out)
    print(mode, "load_s", round(load), "median_s", sorted(o["seconds"] for o in out)[len(out) // 2],
          "peak_gpu_GB", torch.cuda.max_memory_allocated() / 1e9 if torch.cuda.is_available() else 0)
