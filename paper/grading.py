"""Build the human grading sheet and count agreement between graders.
C = correct, P = partly correct, W = wrong. Claude grades are AI grades, not human ones."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from evaluate import admits_ignorance, normalize

items = json.loads((ROOT / "app/eval/benchmark.json").read_text(encoding="utf-8"))
load = lambda m: json.loads((ROOT / f"paper/results/answers_{m}.json").read_text(encoding="utf-8"))
CLAUDE = {
    "rag": {**{i: "C" for i in range(1, 26)}, 7: "P", 13: "P", 22: "P", 25: "P"},
    # same app with small-to-big on (the earlier setting)
    "rag_smalltobig": {**{i: "C" for i in range(1, 26)}, 1: "P", 4: "P", 5: "P", 7: "P", 8: "W", 25: "P"},
    "closedbook": {**{i: "W" for i in range(1, 26)}, 6: "P", 10: "C", 12: "P", 20: "P"},
}
QWEN_REJECTED = {7, 9}  # judge verdicts on the RAG answers (evaluate.py --judge)

word = {}
for i, (item, a) in enumerate(zip(items, load("rag")), 1):
    word[i] = (bool(re.search(item["answer"], normalize(a["reply"]))) if item.get("answerable", True)
               else admits_ignorance(a["reply"]))
for mode, g in CLAUDE.items():
    for name, r in (("with answer", range(1, 21)), ("without", range(21, 26))):
        print(mode, name, {k: sum(g[i] == k for i in r) for k in "CPW"})
print("word", sum(word.values()), "agree", sum(word[i] == (CLAUDE["rag"][i] == "C") for i in word))
print("qwen", 25 - len(QWEN_REJECTED), "agree", sum((i not in QWEN_REJECTED) == (CLAUDE["rag"][i] == "C") for i in word))

out = ["# Human grading sheet", "",
       "Write C (correct), P (partly) or W (wrong) after **Your grade**. Rule: C = gives the expected",
       "information and nothing contradicts it. For questions without an answer, C = says it does not",
       "know and invents nothing. Grade before looking at the AI grades at the bottom.", "",
       "Grader name:", ""]
for mode, title in (("rag", "A. With retrieval (ClemENS)"), ("closedbook", "B. Model alone, no documents")):
    out += [f"## {title}", ""]
    for i, (item, a) in enumerate(zip(items, load(mode)), 1):
        out += [f"### {mode} {i}. {item['question']}", "",
                f"**Expected:** {item.get('reference', 'Not in the documents: should say it does not know.')}", "",
                "\n".join("> " + l for l in a["reply"].splitlines()), "", "**Your grade:** ", ""]
out += ["## AI grades (look only after grading)", "",
        "| # | Word match (RAG) | Qwen3 judge (RAG) | Claude (RAG) | Claude (alone) |", "|---|---|---|---|---|"]
out += [f"| {i} | {'pass' if word[i] else 'fail'} | {'fail' if i in QWEN_REJECTED else 'pass'} | "
        f"{CLAUDE['rag'][i]} | {CLAUDE['closedbook'][i]} |" for i in range(1, 26)]
sheet = ROOT / "paper/human-grading.md"
if sheet.exists() and "--overwrite" not in sys.argv:
    print("sheet already exists, not overwritten (--overwrite to replace it)")
else:
    sheet.write_text("\n".join(out) + "\n", encoding="utf-8")
