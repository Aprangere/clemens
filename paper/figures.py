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
BLUE, GREEN, GREY = "#1f77b4", "#2ca02c", "#dddddd"

# 1. Architecture, full page width: indexing on top, answering below, ChromaDB between
fig, ax = plt.subplots(figsize=(8.0, 3.4))
ax.set_xlim(0, 100); ax.set_ylim(0, 47); ax.axis("off")


def box(x, y, w, h, title, detail="", fill="white", ls="-"):
    ax.add_patch(Rectangle((x, y), w, h, fc=fill, ec=INK, lw=0.8, ls=ls))
    ax.text(x + w / 2, y + h - 2.4, title, ha="center", va="center", fontsize=7.2, weight="bold")
    ax.text(x + w / 2, y + (h - 4) / 2, detail, ha="center", va="center", fontsize=6.2, linespacing=1.25)


def arrow(x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops={"arrowstyle": "-|>", "lw": 0.8, "color": INK})


ax.text(0, 46, "Indexing (done in advance)", fontsize=8, color=BLUE, style="italic")
box(0, 33, 17, 11, "ENS web pages", "addresses found\nby crawling")
box(0, 21.5, 17, 10, "PDF and text files", "guides, notices,\ncontacts")
box(22, 33, 18, 11, "Download", "keep the main text,\ndrop menus\nand footers")
box(22, 21.5, 18, 10, "Extract text", "page by page,\nrepair accents")
box(46, 27, 16, 11, "Cut", "short overlapping\npassages")
box(67, 27, 14, 11, "Encode", "each passage\nbecomes numbers\nfor its meaning")
box(86, 22, 14, 16, "Database", "ChromaDB\n145 sources\n1,250 passages,\neach with\nits source", "#dcebf7")
arrow(17, 38.5, 22, 38.5); arrow(17, 26.5, 22, 26.5)
arrow(40, 38.5, 46, 34.5); arrow(40, 26.5, 46, 30.5)
arrow(62, 32.5, 67, 32.5); arrow(81, 32.5, 86, 32.5)

ax.text(0, 15.5, "Answering (for each question)", fontsize=8, color=BLUE, style="italic")
box(0, 1, 13, 11, "Question", "French or\nEnglish")
box(18, 1, 14, 11, "Encode", "same way as\nthe passages")
box(37, 1, 15, 11, "Search", "20 passages\nclosest in\nmeaning")
box(57, 1, 16, 11, "Reranker *", "bge-reranker-v2-m3\nreads each with the\nquestion, keeps 5", ls="--")
box(78, 1, 22, 11, "Write the answer", "Qwen3, on the laptop\n(online: Nemotron),\nwith links to sources")
for a, b in ((13, 18), (32, 37), (52, 57), (73, 78)):
    arrow(a, 6.5, b, 6.5)
ax.plot([93, 93, 44.5], [22, 17.5, 17.5], color=INK, lw=0.8)
arrow(44.5, 17.5, 44.5, 12)
ax.text(100, -1.5, "* dashed: not in the online version", ha="right", va="center", fontsize=6.2, style="italic")
fig.savefig(OUT / "pipeline.png", dpi=300, bbox_inches="tight")

# 2. Search settings, development set
rows = [("Search by meaning", "rerank0_child0"), ("+ small pieces", "rerank0_child100"),
        ("+ reranker\n(kept)", "rerank1_child0"), ("+ small pieces\nand reranker", "rerank1_child100")]
data = [json.loads((ROOT / f"results/retrieval_{f}.json").read_text(encoding="utf-8")) for _, f in rows]
fig, ax = plt.subplots(figsize=(3.3, 2.6))
y = list(range(len(rows)))
for k, (key, label, color) in enumerate([("hit@1", "right passage comes first", BLUE), ("hit@5", "right passage among the 5 kept", GREEN)]):
    bars = ax.barh([i + (k - 0.5) * 0.38 for i in y], [d[key] * 100 for d in data], 0.38, label=label, color=color)
    ax.bar_label(bars, fmt="%d%%", fontsize=6.5, padding=2)
ax.set_yticks(y, [r[0] for r in rows], fontsize=7.5); ax.invert_yaxis(); ax.set_xlim(0, 116)
ax.set_xticks(range(0, 101, 25)); ax.set_xlabel("% of 20 validation questions", fontsize=8)
ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.35, 1.0), fontsize=7)
ax.spines[["top", "right"]].set_visible(False)
fig.savefig(OUT / "retrieval.png", dpi=300, bbox_inches="tight")

# 3. Answer grades on the test set: ClemENS by a human, model alone by the AI assistant
human = list(json.loads((ROOT / "results/human_grades_test.json").read_text()).values())
rows = [("Model alone\n(AI grades)", (0, 2, 23)), ("ClemENS\n(human grades)", tuple(human.count(k) for k in "CPW"))]
fig, ax = plt.subplots(figsize=(3.3, 1.5))
for y, (name, counts) in enumerate(reversed(rows)):
    left = 0
    for n, color, label in zip(counts, [BLUE, GREEN, GREY], ["correct", "partly", "wrong"]):
        ax.barh(y, n, left=left, color=color, label=label if y == 0 else None)
        if n:
            ax.text(left + n / 2, y, str(n), ha="center", va="center", fontsize=8, color="white" if color != GREY else INK)
        left += n
ax.set_yticks(range(2), [r[0] for r in reversed(rows)], fontsize=8); ax.set_xlim(0, 25)
ax.set_xlabel("test answers (out of 25)", fontsize=8)
ax.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.4, 1.0), fontsize=7.5)
ax.spines[["top", "right"]].set_visible(False)
fig.savefig(OUT / "answers.png", dpi=300, bbox_inches="tight")
