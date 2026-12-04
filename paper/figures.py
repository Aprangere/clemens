"""Draw the report figures from paper/results/. Run from the repository root."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "figures"
plt.rcParams.update({"font.family": "serif", "font.size": 9})
INK, RED = "#222222", "#7a1f2b"

# 1. Architecture, full page width: indexing on top, answering below, ChromaDB between
fig, ax = plt.subplots(figsize=(8.0, 3.4))
ax.set_xlim(0, 100); ax.set_ylim(0, 47); ax.axis("off")


def box(x, y, w, h, title, detail="", fill="white"):
    ax.add_patch(Rectangle((x, y), w, h, fc=fill, ec=INK, lw=0.8))
    ax.text(x + w / 2, y + h - 2.4, title, ha="center", va="center", fontsize=7.2, weight="bold")
    ax.text(x + w / 2, y + (h - 4) / 2, detail, ha="center", va="center", fontsize=6.2, linespacing=1.25)


def arrow(x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops={"arrowstyle": "-|>", "lw": 0.8, "color": INK})


ax.text(0, 46, "Indexing (done in advance)", fontsize=8, color=RED, style="italic")
box(0, 33, 17, 11, "ENS web pages", "hand-picked URL list\n(found by crawling)")
box(0, 21.5, 17, 10, "PDF and text files", "guides, notices,\ncontacts")
box(22, 33, 18, 11, "Fetch and strip", "requests +\nBeautifulSoup; menus,\nfooters removed")
box(22, 21.5, 18, 10, "Extract text", "PyMuPDF, page by\npage; accents repaired")
box(46, 27, 16, 11, "Cut", "passages of 400\ntokens, 60 overlap")
box(67, 27, 14, 11, "Embed", "multilingual-\ne5-base")
box(86, 22, 14, 16, "ChromaDB", "on disk\n145 sources\n1,250 passages\n(vector + text\n+ source)", "#f3e9ea")
arrow(17, 38.5, 22, 38.5); arrow(17, 26.5, 22, 26.5)
arrow(40, 38.5, 46, 34.5); arrow(40, 26.5, 46, 30.5)
arrow(62, 32.5, 67, 32.5); arrow(81, 32.5, 86, 32.5)

ax.text(0, 15.5, "Answering (for each question)", fontsize=8, color=RED, style="italic")
box(0, 1, 13, 11, "Question", "French or\nEnglish")
box(18, 1, 14, 11, "Embed", "same e5\nmodel")
box(37, 1, 15, 11, "Search", "20 closest\npassages")
box(57, 1, 16, 11, "Rerank", "bge-reranker-\nv2-m3 keeps 5")
box(78, 1, 22, 11, "Write the answer", "Qwen3-4B, 4-bit, on the\nlaptop (online backup);\nanswer + source links")
for a, b in ((13, 18), (32, 37), (52, 57), (73, 78)):
    arrow(a, 6.5, b, 6.5)
ax.plot([93, 93, 44.5], [22, 17.5, 17.5], color=INK, lw=0.8)
arrow(44.5, 17.5, 44.5, 12)
fig.savefig(OUT / "pipeline.png", dpi=300, bbox_inches="tight")

# 2. Search settings, development set
rows = [("E5 search only", "rerank0_child0"), ("E5 + small-to-big", "rerank0_child100"),
        ("E5 + reranker (kept)", "rerank1_child0"), ("E5 + small-to-big\n+ reranker", "rerank1_child100")]
data = [json.loads((ROOT / f"results/retrieval_{f}.json").read_text(encoding="utf-8")) for _, f in rows]
fig, ax = plt.subplots(figsize=(3.3, 2.6))
y = list(range(len(rows)))
for k, (key, label, color) in enumerate([("hit@1", "right passage ranked first", RED), ("hit@5", "right passage in top 5", "#d9a5ab")]):
    bars = ax.barh([i + (k - 0.5) * 0.38 for i in y], [d[key] * 100 for d in data], 0.38, label=label, color=color)
    ax.bar_label(bars, fmt="%d%%", fontsize=6.5, padding=2)
ax.set_yticks(y, [r[0] for r in rows], fontsize=7.5); ax.invert_yaxis(); ax.set_xlim(0, 116)
ax.set_xticks(range(0, 101, 25)); ax.set_xlabel("% of 20 development questions", fontsize=8)
ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.35, 1.0), fontsize=7)
ax.spines[["top", "right"]].set_visible(False)
fig.savefig(OUT / "retrieval.png", dpi=300, bbox_inches="tight")

# 3. Answer grades on the test set: ClemENS by a human, model alone by the AI assistant
human = list(json.loads((ROOT / "results/human_grades_test.json").read_text()).values())
rows = [("Model alone\n(AI grades)", (0, 2, 23)), ("ClemENS\n(human grades)", tuple(human.count(k) for k in "CPW"))]
fig, ax = plt.subplots(figsize=(3.3, 1.5))
for y, (name, counts) in enumerate(reversed(rows)):
    left = 0
    for n, color, label in zip(counts, ["#3f7a3d", "#c99a22", "#a63d3d"], ["correct", "partly", "wrong"]):
        ax.barh(y, n, left=left, color=color, label=label if y == 0 else None)
        if n:
            ax.text(left + n / 2, y, str(n), ha="center", va="center", fontsize=8, color="white")
        left += n
ax.set_yticks(range(2), [r[0] for r in reversed(rows)], fontsize=8); ax.set_xlim(0, 25)
ax.set_xlabel("test answers (out of 25)", fontsize=8)
ax.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.4, 1.0), fontsize=7.5)
ax.spines[["top", "right"]].set_visible(False)
fig.savefig(OUT / "answers.png", dpi=300, bbox_inches="tight")
