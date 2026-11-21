"""Shared fixtures: a small synthetic two-article magazine PDF."""
from pathlib import Path

import pymupdf
import pytest

FOOTER = "THE ECONOMIST NOVEMBER 1ST 2026"


def _page(doc, kicker, title, left, right, number, with_head=True):
    page = doc.new_page(width=612, height=792)
    y = 60
    if with_head:
        page.insert_textbox(pymupdf.Rect(50, 40, 300, 56), kicker, fontsize=9, fontname="hebo")
        page.insert_textbox(pymupdf.Rect(50, 60, 560, 110), title, fontsize=26, fontname="hebo")
        y = 130
    page.insert_textbox(pymupdf.Rect(50, y, 290, 700), left, fontsize=10, fontname="helv")
    page.insert_textbox(pymupdf.Rect(320, y, 560, 700), right, fontsize=10, fontname="helv")
    page.insert_textbox(pymupdf.Rect(50, 760, 450, 775), FOOTER, fontsize=8, fontname="helv")
    page.insert_textbox(pymupdf.Rect(520, 760, 560, 775), str(number), fontsize=8, fontname="helv")
    return page


@pytest.fixture
def synthetic_pdf(tmp_path) -> Path:
    doc = pymupdf.open()
    _page(doc, "BRITAIN", "Tea and sympathy",
          "LEFTONE alpha beta gamma delta epsilon.", "RIGHTONE zeta eta theta iota kappa.", 1)
    _page(doc, "", "", "LEFTTWO lambda mu nu xi omicron.", "RIGHTTWO pi rho sigma tau upsilon.", 2,
          with_head=False)
    _page(doc, "CHINA", "Dragons and data",
          "LEFTTHREE one two three four five.", "RIGHTTHREE six seven eight nine ten.", 3)
    # image-only page (no text except the running footer)
    page = doc.new_page(width=612, height=792)
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
    pix.set_rect(pix.irect, (200, 30, 30))
    page.insert_image(pymupdf.Rect(100, 100, 500, 500), pixmap=pix)
    page.insert_textbox(pymupdf.Rect(50, 760, 450, 775), FOOTER, fontsize=8, fontname="helv")
    page.insert_textbox(pymupdf.Rect(520, 760, 560, 775), "4", fontsize=8, fontname="helv")
    path = tmp_path / "issue.pdf"
    doc.save(path)
    doc.close()
    return path
