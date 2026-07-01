"""Tests for binary-format text extractors and logging in ingest.py."""

# fmt: off

import logging

import openpyxl
from docx import Document
from pptx import Presentation

import importlib

from docsingest.ingest import (
    extract_text_from_docx,
    extract_text_from_pdf,
    extract_text_from_pptx,
    extract_text_from_xls,
    extract_text_from_xlsx,
    ingest_documents,
    setup_logging,
)

ingest_module = importlib.import_module("docsingest.ingest")


def test_extract_text_from_docx(tmp_path):
    p = tmp_path / "d.docx"
    doc = Document()
    doc.add_paragraph("First paragraph.")
    doc.add_paragraph("Second paragraph.")
    doc.save(str(p))
    out = extract_text_from_docx(str(p))
    assert "First paragraph." in out
    assert "Second paragraph." in out


def test_extract_text_from_xlsx(tmp_path):
    p = tmp_path / "d.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Header1", "Header2"])
    ws.append(["value_a", "value_b"])
    wb.save(str(p))
    out = extract_text_from_xlsx(str(p))
    assert "Header1" in out
    assert "value_a" in out


def test_extract_text_from_pptx(tmp_path):
    p = tmp_path / "d.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "Slide Title Here"
    prs.save(str(p))
    out = extract_text_from_pptx(str(p))
    assert "Slide Title Here" in out


def test_extract_text_from_docx_bad_file(tmp_path):
    p = tmp_path / "bad.docx"
    p.write_text("not a real docx")
    out = extract_text_from_docx(str(p))
    assert out.startswith("[Error extracting text")


def test_extract_text_from_xlsx_bad_file(tmp_path):
    p = tmp_path / "bad.xlsx"
    p.write_text("not a real xlsx")
    out = extract_text_from_xlsx(str(p))
    assert out.startswith("[Error extracting text")


def test_extract_text_from_xls_bad_file(tmp_path):
    p = tmp_path / "bad.xls"
    p.write_text("not a real xls")
    out = extract_text_from_xls(str(p))
    assert out.startswith("[Error extracting text")


def test_extract_text_from_pdf_bad_file(tmp_path):
    p = tmp_path / "bad.pdf"
    p.write_text("not a real pdf")
    out = extract_text_from_pdf(str(p))
    assert out.startswith("[Error extracting text")


def test_extract_text_from_pptx_bad_file(tmp_path):
    p = tmp_path / "bad.pptx"
    p.write_text("not a real pptx")
    out = extract_text_from_pptx(str(p))
    assert out.startswith("[Error extracting text")


def test_ingest_documents_verbose_logging(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.txt").write_text("content")
    result = ingest_documents(str(tmp_path), verbose=True)
    assert result["log_file"] is not None
    assert (tmp_path / "logs" / "docsingest.log").exists()


def test_ingest_documents_logs_extraction_errors(
    tmp_path, monkeypatch, caplog
):
    # Force the txt extractor to raise so the error branch is exercised.
    def boom(_path):
        raise ValueError("boom")

    monkeypatch.setattr(ingest_module, "_extract_text_from_txt", boom)
    (tmp_path / "a.txt").write_text("content")
    with caplog.at_level(logging.ERROR):
        result = ingest_documents(str(tmp_path), verbose=True)
    assert result["document_groups"] == {}


def test_setup_logging_returns_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = setup_logging()
    assert path.endswith("docsingest.log")

# fmt: on
