"""
Measure retrieval quality on the questions in app/eval/questions.json.

A retrieved passage counts as correct when it comes from an expected source AND
contains the expected answer. Run this before and after any retrieval change.

Usage:
    python app/evaluate.py             # scores
    python app/evaluate.py --misses    # also list the questions that fail

Metrics:
    hit@1     share of questions whose first passage is correct
    hit@N     share with a correct passage among the N passages given to the LLM
    MRR@10    average of 1/rank of the first correct passage (0 beyond rank 10)
"""

import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

from config import EMBED_MODEL, RERANK_MODEL, TOP_N

QUESTIONS = Path(__file__).parent / "eval" / "questions.json"
DEPTH = 10


def normalize(text: str) -> str:
    """Lowercase and drop accents, so matching ignores typography."""
    text = unicodedata.normalize("NFKD", text.replace("’", "'"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[´`ˆ¨¸] ?", "", text)
    return re.sub(r"\s+", " ", text).lower()


def is_correct(item: dict, source: str, text: str) -> bool:
    return any(s in source for s in item["sources"]) and bool(
        re.search(item["answer"], normalize(text))
    )


def score(items: list[dict], search) -> dict:
    """`search(question)` returns a ranked list of (source, text)."""
    ranks, times = [], []
    for item in items:
        start = time.perf_counter()
        results = search(item["question"])[:DEPTH]
        times.append(time.perf_counter() - start)
        ranks.append(
            next((i for i, (s, t) in enumerate(results, 1) if is_correct(item, s, t)), None)
        )
    n = len(items)
    return {
        "hit@1": sum(r == 1 for r in ranks) / n,
        f"hit@{TOP_N}": sum(r is not None and r <= TOP_N for r in ranks) / n,
        f"MRR@{DEPTH}": sum(1 / r for r in ranks if r) / n,
        "median_s": sorted(times)[n // 2],
        "ranks": ranks,
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--misses", action="store_true", help="Lister les questions ratées")
    args = parser.parse_args()

    from retrieval import retrieve

    items = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    retrieve(items[0]["question"], top_n=DEPTH)  # load the models before timing

    def search(question):
        return [
            (n.node.metadata.get("source", ""), n.node.get_content())
            for n in retrieve(question, top_n=DEPTH)
        ]

    result = score(items, search)
    print(f"\nEmbedding : {EMBED_MODEL}")
    print(f"Reranker  : {RERANK_MODEL or 'aucun'}")
    print(f"Questions : {len(items)}\n")
    for key, value in result.items():
        if key == "median_s":
            print(f"  temps médian : {value:.2f} s")
        elif key != "ranks":
            print(f"  {key:<8} {value:.0%}" if key.startswith("hit") else f"  {key:<8} {value:.2f}")

    if args.misses:
        print(f"\nHors des {TOP_N} premiers passages :")
        for item, rank in zip(items, result["ranks"]):
            if rank is None or rank > TOP_N:
                print(f"  [rang {rank or '>' + str(DEPTH)}] {item['question']}")


if __name__ == "__main__":
    main()
