"""Test-set grades (AI assistant, not human) and a Word table to check them by hand.
Run from the repository root. Does not overwrite the table once it exists (--overwrite)."""
import json, re, sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "paper" / "test_set_review.docx"
load = lambda p: json.loads((ROOT / p).read_text(encoding="utf-8"))

# C = correct, P = partly, W = wrong. Anything not listed is C (ClemENS) or W (model alone).
RAG = {
    11: ("P", "4 months is right, but says the stage must be abroad; the page says preferably abroad."),
    13: ("W", "Expected white bin, says green. The 2022 manual does say green: the two documents disagree."),
    19: ("P", "Right body, but expands DG as “Direction Générale”; it is the students' Délégation Générale."),
    24: ("P", "Says it does not know, but adds a link that is not one of our pages, labelled as news."),
    25: ("P", "Answers a flat “no” when the documents say nothing about laptops."),
}
ALONE = {12: ("P", "Gives 60 ECTS only as a general rule, and says ENS does not assign them."),
         24: ("P", "Says it does not know, but claims the date is not yet published.")}
NOTES_OK = {
    4: "Contact addresses it adds are in two FAQ pages.",
    6: "The NextCloud exception it mentions is in the document.",
    7: "The repayment clause is in the admissions notice.",
    8: "The sentence it quotes is in the agenda page.",
    23: "Borderline: starts with “No”, but says the documents do not mention it.",
}


def grade(table, i, default):
    return table.get(i, (default, ""))


def main():
    items = load("app/eval/test.json")
    rag = load("paper/results/answers_rag_test.json")
    alone = load("paper/results/answers_closedbook_test.json")
    for name, table, default in (("ClemENS", RAG, "C"), ("alone", ALONE, "W")):
        g = [grade(table, i, default)[0] for i in range(1, 26)]
        print(name, {k: g.count(k) for k in "CPW"}, "answerable", {k: g[:20].count(k) for k in "CPW"})
    if OUT.exists() and "--overwrite" not in sys.argv:
        return print("table exists, not overwritten (--overwrite to replace it)")

    doc = Document()
    s = doc.sections[0]
    s.orientation = WD_ORIENT.LANDSCAPE
    s.page_width, s.page_height = Inches(11.69), Inches(8.27)
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Inches(0.5)
    doc.styles["Normal"].font.size = Pt(8.5)
    doc.add_heading("ClemENS test set: questions, expected answers, replies and AI grades", 1)
    doc.add_paragraph("C = correct, P = partly, W = wrong. Correct: gives the expected information and nothing "
                      "contradicts it; if the documents have no answer, says so and invents nothing. "
                      "Write your own grade in the last column. Model-alone replies are in "
                      "paper/results/answers_closedbook_test.json.")
    widths = [0.3, 1.8, 1.7, 4.3, 1.9, 0.6]
    t = doc.add_table(rows=1, cols=len(widths))
    t.style = "Table Grid"
    for cell, text in zip(t.rows[0].cells, ["#", "Question", "Expected (source)", "ClemENS reply", "AI grade and reason", "Yours"]):
        cell.text = text
        cell.paragraphs[0].runs[0].bold = True
    header = t.rows[0]._tr.get_or_add_trPr()
    header.append(header.makeelement(qn("w:tblHeader"), {}))
    for i, (item, a) in enumerate(zip(items, rag), 1):
        g, why = grade(RAG, i, "C")
        expected = (f"{item['reference']}\n({item['sources'][0]})" if item.get("answerable", True)
                    else "Not in the documents: should say it does not know.")
        reply = re.sub(r"\[([^\]]*)\]\(([^)]*)\)", r"\1 <\2>", a["reply"]).replace("**", "")
        reply = re.sub(r"\n\s*\n", "\n", reply)
        alone_g = grade(ALONE, i, "W")[0]
        values = [str(i), item["question"], expected, reply,
                  f"{g}. {why or NOTES_OK.get(i, '')}\n(model alone: {alone_g})", ""]
        for cell, text in zip(t.add_row().cells, values):
            cell.text = text
    for row in t.rows:
        for cell, w in zip(row.cells, widths):
            cell.width = Inches(w)
    doc.save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    main()
