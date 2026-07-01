"""File-based sanitization tests for OOXML/PDF analyze() and sanitize()."""

# fmt: off

import zipfile

import openpyxl
import pytest
from docx import Document

from docsingest.compliance.sanitizer import (
    DocumentSanitizer,
    FindingType,
)


@pytest.fixture
def sanitizer():
    return DocumentSanitizer()


def _make_docx(path, author="Jane Analyst", title="Sensitive Report"):
    doc = Document()
    doc.add_paragraph("Body content of the document.")
    props = doc.core_properties
    props.author = author
    props.title = title
    doc.save(str(path))


def _make_xlsx(path, hidden_sheet=False):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "visible"
    if hidden_sheet:
        hidden = wb.create_sheet("secret")
        hidden["A1"] = "classified"
        hidden.sheet_state = "hidden"
    wb.save(str(path))


# --- analyze() on real OOXML ---


def test_analyze_docx_metadata(sanitizer, tmp_path):
    p = tmp_path / "doc.docx"
    _make_docx(p)
    report = sanitizer.analyze(str(p))
    assert report.file_type == ".docx"
    assert report.sha256_before is not None
    assert any(f.finding_type == FindingType.METADATA for f in report.findings)
    assert report.metadata_stripped  # identifying metadata extracted


def test_analyze_xlsx_hidden_sheet(sanitizer, tmp_path):
    p = tmp_path / "book.xlsx"
    _make_xlsx(p, hidden_sheet=True)
    report = sanitizer.analyze(str(p))
    assert report.hidden_content_detected is True
    assert any(
        f.finding_type == FindingType.HIDDEN_TEXT
        for f in report.findings
    )


def test_analyze_docx_with_macro(sanitizer, tmp_path):
    p = tmp_path / "macro.docx"
    with zipfile.ZipFile(str(p), "w") as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
        zf.writestr("word/document.xml", "<w:document/>")
        zf.writestr("word/vbaProject.bin", b"\x00" * 64)
    report = sanitizer.analyze(str(p))
    assert report.macros_detected is True
    assert any(
        f.finding_type == FindingType.MACRO_SCRIPT
        for f in report.findings
    )


def test_analyze_docx_embedded_and_comments_and_tracked(sanitizer, tmp_path):
    p = tmp_path / "rich.docx"
    tracked = (
        "<w:document><w:body>"
        "<w:ins >inserted</w:ins><w:del >deleted</w:del>"
        "</w:body></w:document>"
    )
    with zipfile.ZipFile(str(p), "w") as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
        zf.writestr("word/document.xml", tracked)
        zf.writestr("word/embeddings/oleObject1.bin", b"\x00" * 32)
        zf.writestr(
            "word/comments.xml",
            "<w:comments><w:comment >note</w:comment></w:comments>",
        )
    report = sanitizer.analyze(str(p))
    types = {f.finding_type for f in report.findings}
    assert FindingType.EMBEDDED_FILE in types
    assert FindingType.COMMENTS in types
    assert FindingType.TRACKED_CHANGES in types


def test_analyze_bad_zip_docx(sanitizer, tmp_path):
    p = tmp_path / "corrupt.docx"
    p.write_bytes(b"not a zip file at all")
    report = sanitizer.analyze(str(p))
    # Should not raise; produces a finding about invalid OOXML archive
    assert report.file_type == ".docx"
    assert report.sha256_before is not None


# --- analyze() on PDF with rich indicators ---


def test_analyze_pdf_js_form_embedded(sanitizer, tmp_path):
    p = tmp_path / "doc.pdf"
    pdf = (
        b"%PDF-1.4\n"
        b"3 0 obj\n<< /Title (Secret) /Author (Agent) /Producer (Tool) >>\n"
        b"endobj\n"
        b"4 0 obj\n<< /JavaScript (app.alert\\(1\\)) >>\nendobj\n"
        b"5 0 obj\n<< /AcroForm 6 0 R >>\nendobj\n"
        b"7 0 obj\n<< /EmbeddedFile 8 0 R >>\nendobj\n"
        b"%%EOF"
    )
    p.write_bytes(pdf)
    report = sanitizer.analyze(str(p))
    types = {f.finding_type for f in report.findings}
    assert FindingType.METADATA in types
    assert FindingType.MACRO_SCRIPT in types  # JavaScript
    assert FindingType.EMBEDDED_FILE in types
    assert FindingType.HIDDEN_TEXT in types  # AcroForm


# --- sanitize() ---


def test_sanitize_docx_produces_output(sanitizer, tmp_path):
    p = tmp_path / "doc.docx"
    _make_docx(p)
    out = tmp_path / "doc_clean.docx"
    report = sanitizer.sanitize(str(p), output_path=str(out))
    assert out.exists()
    assert report.sanitized is True
    assert report.sha256_after is not None


def test_sanitize_ooxml_strips_macro(sanitizer, tmp_path):
    p = tmp_path / "macro.docx"
    with zipfile.ZipFile(str(p), "w") as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
        zf.writestr("word/document.xml", "<w:document/>")
        zf.writestr("word/vbaProject.bin", b"\x00" * 64)
    out = tmp_path / "macro_clean.docx"
    sanitizer.sanitize(str(p), output_path=str(out))
    with zipfile.ZipFile(str(out)) as zf:
        assert "word/vbaProject.bin" not in zf.namelist()


def test_sanitize_default_output_path(sanitizer, tmp_path):
    p = tmp_path / "doc.docx"
    _make_docx(p)
    report = sanitizer.sanitize(str(p))
    assert (tmp_path / "doc_sanitized.docx").exists()
    assert report.sanitized is True


def test_sanitize_pdf_is_copied_not_modified(sanitizer, tmp_path):
    p = tmp_path / "doc.pdf"
    p.write_bytes(b"%PDF-1.4\n%%EOF")
    out = tmp_path / "doc_clean.pdf"
    report = sanitizer.sanitize(str(p), output_path=str(out))
    assert out.exists()
    assert report.sanitized is False
    assert "NOT_SANITIZED" in report.summary


def test_sanitize_unsupported_format(sanitizer, tmp_path):
    p = tmp_path / "doc.txt"
    p.write_text("plain text")
    out = tmp_path / "doc_clean.txt"
    report = sanitizer.sanitize(str(p), output_path=str(out))
    assert out.exists()
    assert report.sanitized is False
    assert "not supported" in report.summary.lower()


def test_sanitize_image_strips_metadata(sanitizer, tmp_path):
    from PIL import Image

    p = tmp_path / "pic.png"
    Image.new("RGB", (8, 8), color="red").save(str(p))
    out = tmp_path / "pic_clean.png"
    report = sanitizer.sanitize(str(p), output_path=str(out))
    assert out.exists()
    assert report.sanitized is True
    assert report.sha256_after is not None

# fmt: on
