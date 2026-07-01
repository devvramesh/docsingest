"""File-based tests for the DocumentSanitizer (analyze/sanitize on disk)."""

import zipfile

import pytest

from docsingest.compliance.sanitizer import DocumentSanitizer


@pytest.fixture
def sanitizer():
    return DocumentSanitizer()


def _make_docx(path, paragraphs):
    import docx

    document = docx.Document()
    for para in paragraphs:
        document.add_paragraph(para)
    document.save(str(path))
    return str(path)


# --- analyze() on real files ---


def test_analyze_missing_file_raises(sanitizer):
    with pytest.raises(FileNotFoundError):
        sanitizer.analyze("/no/such/file.docx")


def test_analyze_text_file_on_disk(sanitizer, tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("Nothing suspicious here.", encoding="utf-8")
    report = sanitizer.analyze(str(f))
    assert report.filename == "notes.txt"
    assert report.file_type == ".txt"
    assert report.file_size_bytes > 0
    assert len(report.sha256_before) == 64


def test_analyze_text_file_flags_hidden_content(sanitizer, tmp_path):
    f = tmp_path / "sneaky.txt"
    f.write_text("visible\u200bhidden", encoding="utf-8")
    report = sanitizer.analyze(str(f))
    assert report.hidden_content_detected is True


def test_analyze_text_file_flags_scripts(sanitizer, tmp_path):
    f = tmp_path / "script.md"
    f.write_text("<script>alert('x')</script>", encoding="utf-8")
    report = sanitizer.analyze(str(f))
    assert report.macros_detected is True
    assert report.risk_score > 0


def test_analyze_text_file_flags_suspicious_links(sanitizer, tmp_path):
    f = tmp_path / "links.txt"
    f.write_text("See http://192.168.0.1/collect for details.", encoding="utf-8")
    report = sanitizer.analyze(str(f))
    assert report.suspicious_links


def test_analyze_docx(sanitizer, tmp_path):
    path = _make_docx(tmp_path / "doc.docx", ["Hello world", "Second paragraph"])
    report = sanitizer.analyze(path)
    assert report.file_type == ".docx"
    assert report.sha256_before


# --- sanitize() workflow ---


def test_sanitize_docx_creates_output(sanitizer, tmp_path):
    path = _make_docx(tmp_path / "doc.docx", ["Content here"])
    out = tmp_path / "clean.docx"
    report = sanitizer.sanitize(path, output_path=str(out))
    assert out.exists()
    assert report.sanitized is True
    assert report.sha256_after is not None


def test_sanitize_docx_default_output_path(sanitizer, tmp_path):
    path = _make_docx(tmp_path / "doc.docx", ["Content here"])
    report = sanitizer.sanitize(path)
    expected = tmp_path / "doc_sanitized.docx"
    assert expected.exists()
    assert report.sanitized is True


def test_sanitize_docx_removes_macro_file(sanitizer, tmp_path):
    """A vbaProject.bin entry must be stripped from the sanitized output."""
    path = _make_docx(tmp_path / "macro.docx", ["Body"])
    # Inject a fake macro file into the OOXML zip.
    with zipfile.ZipFile(path, "a") as zf:
        zf.writestr("word/vbaProject.bin", b"\x00fake macro bytes")

    out = tmp_path / "clean.docx"
    sanitizer.sanitize(path, output_path=str(out))
    with zipfile.ZipFile(out, "r") as zf:
        names = zf.namelist()
    assert not any("vbaproject.bin" in n.lower() for n in names)


def test_sanitize_unsupported_format_copies_file(sanitizer, tmp_path):
    src = tmp_path / "data.txt"
    src.write_text("plain", encoding="utf-8")
    out = tmp_path / "data_out.txt"
    report = sanitizer.sanitize(str(src), output_path=str(out))
    assert out.exists()
    assert report.sanitized is False
    assert "NOT_SANITIZED" in report.summary


def test_sanitize_pdf_copies_without_modification(sanitizer, tmp_path):
    src = tmp_path / "doc.pdf"
    src.write_bytes(b"%PDF-1.4 minimal")
    out = tmp_path / "doc_out.pdf"
    report = sanitizer.sanitize(str(src), output_path=str(out))
    assert out.exists()
    assert out.read_bytes() == src.read_bytes()
    assert report.sanitized is False


# --- helper methods ---


def test_strip_tracked_changes_xml(sanitizer):
    xml = (
        "<w:p><w:del><w:t>removed</w:t></w:del>"
        "<w:ins><w:t>kept</w:t></w:ins>"
        "<w:rPrChange>x</w:rPrChange></w:p>"
    )
    cleaned = sanitizer._strip_tracked_changes_xml(xml)
    assert "removed" not in cleaned
    assert "kept" in cleaned
    assert "rPrChange" not in cleaned


def test_extract_raw_text_from_text_file(sanitizer, tmp_path):
    f = tmp_path / "x.txt"
    f.write_text("raw content", encoding="utf-8")
    assert sanitizer._extract_raw_text(str(f), ".txt") == "raw content"


def test_extract_raw_text_unknown_extension_returns_empty(sanitizer, tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"\x00\x01")
    assert sanitizer._extract_raw_text(str(f), ".bin") == ""


def test_compute_sha256_matches_hashlib(sanitizer, tmp_path):
    import hashlib

    f = tmp_path / "x.txt"
    data = b"hash me"
    f.write_bytes(data)
    assert sanitizer._compute_sha256(str(f)) == hashlib.sha256(data).hexdigest()
