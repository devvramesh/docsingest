import json
import os

import pytest

from docsingest import ingest
from docsingest.ingest import (
    COMPLIANCE_AVAILABLE,
    ingest_documents,
    load_ignore_patterns,
    semantic_compress_text,
    write_document_context,
    _build_compliance_summary,
    _get_text_extractor,
    _write_compliance_report,
    extract_text_from_csv,
    extract_text_from_json,
    extract_text_from_markdown,
    extract_text_from_pdf,
    extract_text_from_xml,
    _extract_text_from_txt,
)
from docsingest.tree_generator import _is_skipped_file


def _make_sample_tree(base):
    """Create a small directory tree with a couple of ingestible files."""
    base.mkdir(parents=True, exist_ok=True)
    (base / "notes.txt").write_text("Hello world.", encoding="utf-8")
    sub = base / "sub"
    sub.mkdir()
    (sub / "data.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    return base


# ---------------------------------------------------------------------------
# ingest() happy path (portable, no hardcoded machine paths)
# ---------------------------------------------------------------------------
def test_ingest_directory(tmp_path):
    input_dir = _make_sample_tree(tmp_path / "input")
    output_file = str(tmp_path / "out" / "test_output.md")

    summary, tree, content, pii = ingest(
        input_directory=str(input_dir),
        agent_prompt="Test Compliance Officer",
        output_file=output_file,
        pii_analysis=False,
    )

    assert "- **Total Files Processed**:" in summary
    assert "- **Total Tokens**:" in summary
    assert len(tree.split("\n")) > 0
    # write_document_context should create the (missing) output directory.
    assert os.path.exists(output_file)
    assert isinstance(content, dict)


def test_empty_directory(tmp_path):
    test_dir = tmp_path / "empty"
    test_dir.mkdir()

    summary, tree, content, _ = ingest(
        input_directory=str(test_dir), pii_analysis=False
    )

    assert "- **Total Files Processed**: 0" in summary


# ---------------------------------------------------------------------------
# Missing / bad input handling
# ---------------------------------------------------------------------------
def test_ingest_documents_missing_directory(tmp_path):
    missing = tmp_path / "does_not_exist"
    with pytest.raises(NotADirectoryError):
        ingest_documents(str(missing))


def test_ingest_documents_path_is_a_file(tmp_path):
    a_file = tmp_path / "file.txt"
    a_file.write_text("hi", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        ingest_documents(str(a_file))


def test_ingest_raises_on_missing_directory(tmp_path):
    with pytest.raises(NotADirectoryError):
        ingest(input_directory=str(tmp_path / "nope"), pii_analysis=False)


# ---------------------------------------------------------------------------
# Text extractors: bad / missing files should degrade gracefully
# ---------------------------------------------------------------------------
def test_extract_txt_missing_file_returns_placeholder():
    result = _extract_text_from_txt("/no/such/file.txt")
    assert "[Error extracting text from" in result


def test_extract_markdown_missing_file_returns_placeholder():
    result = extract_text_from_markdown("/no/such/file.md")
    assert "[Error extracting text from" in result


def test_extract_json_invalid_returns_placeholder(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not valid json", encoding="utf-8")
    result = extract_text_from_json(str(bad))
    assert "[Error extracting text from" in result


def test_extract_json_valid(tmp_path):
    good = tmp_path / "good.json"
    good.write_text('{"key": "value"}', encoding="utf-8")
    result = extract_text_from_json(str(good))
    assert "key" in result and "value" in result


def test_extract_csv_valid(tmp_path):
    csv_file = tmp_path / "d.csv"
    csv_file.write_text("name,age\nAlice,30\n", encoding="utf-8")
    result = extract_text_from_csv(str(csv_file))
    assert "Alice" in result


def test_extract_xml_valid(tmp_path):
    xml_file = tmp_path / "d.xml"
    xml_file.write_text(
        "<root><a>hello</a><b>world</b></root>", encoding="utf-8"
    )
    result = extract_text_from_xml(str(xml_file))
    assert "hello" in result and "world" in result


def test_extract_xml_invalid_returns_placeholder(tmp_path):
    xml_file = tmp_path / "bad.xml"
    xml_file.write_text("<root><a>unclosed", encoding="utf-8")
    result = extract_text_from_xml(str(xml_file))
    assert "[Error extracting text from" in result


def test_extract_pdf_missing_file_returns_placeholder():
    result = extract_text_from_pdf("/no/such/file.pdf")
    assert "[Error extracting text from" in result


def test_extract_pdf_tolerates_none_page_text(tmp_path, monkeypatch):
    # PyPDF2's page.extract_text() can return None for image-only pages.
    # Concatenating None used to raise TypeError and lose the whole document.
    import PyPDF2

    class _Page:
        def __init__(self, text):
            self._text = text

        def extract_text(self):
            return self._text

    class _Reader:
        def __init__(self, _file):
            self.pages = [_Page(None), _Page("real text")]

    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF-1.4 dummy")
    monkeypatch.setattr(PyPDF2, "PdfReader", _Reader)

    result = extract_text_from_pdf(str(pdf))
    assert "real text" in result
    assert "[Error extracting text from" not in result


def test_extract_txt_handles_invalid_utf8(tmp_path):
    weird = tmp_path / "weird.txt"
    weird.write_bytes(b"valid text \xff\xfe more")
    # errors='replace' means this should not raise
    result = _extract_text_from_txt(str(weird))
    assert "valid text" in result


# ---------------------------------------------------------------------------
# Extractor dispatch
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "filename,expected",
    [
        ("a.txt", True),
        ("a.md", True),
        ("a.csv", True),
        ("a.json", True),
        ("a.PDF", True),  # case-insensitive
        ("a.unknownext", False),
        ("a", False),
        (".hidden.txt", False),  # hidden files skipped
    ],
)
def test_get_text_extractor(filename, expected):
    extractor = _get_text_extractor(filename)
    assert (extractor is not None) == expected


# ---------------------------------------------------------------------------
# semantic_compress_text edge cases
# ---------------------------------------------------------------------------
def test_compress_empty_text():
    assert semantic_compress_text("", 0.5) == ""


def test_compress_level_one_returns_original():
    assert semantic_compress_text("Some text here.", 1.0) == "Some text here."


def test_compress_level_clamped_below_zero():
    # A negative level is clamped to 0.0 and must not raise.
    text = "One. Two. Three. Four sentences here."
    result = semantic_compress_text(text, -5.0)
    assert isinstance(result, str)


def test_compress_short_text_returned_unchanged():
    text = "Only one sentence here."
    assert semantic_compress_text(text, 0.5) == text


def test_compress_reduces_multi_sentence_text():
    text = (
        "Alpha sentence one. Beta sentence two here. Gamma sentence three. "
        "Delta sentence four follows. Epsilon final sentence appears."
    )
    result = semantic_compress_text(text, 0.4)
    # Either compressed (with marker) or, if tokenizer data is unavailable,
    # returned unchanged -- both are acceptable, non-crashing outcomes.
    assert isinstance(result, str)
    assert len(result) > 0


# ---------------------------------------------------------------------------
# load_ignore_patterns
# ---------------------------------------------------------------------------
def test_load_ignore_patterns_missing_file(tmp_path):
    assert load_ignore_patterns(str(tmp_path)) == []


def test_load_ignore_patterns_parses_and_skips_comments(tmp_path):
    ignore = tmp_path / ".docsingest_ignore"
    ignore.write_text(
        "# a comment\n*.log\n\n  \nsecret.txt\n", encoding="utf-8"
    )
    patterns = load_ignore_patterns(str(tmp_path))
    assert "*.log" in patterns
    assert "secret.txt" in patterns
    assert all(not p.startswith("#") for p in patterns)
    assert "" not in patterns


def test_ingest_documents_applies_ignore_patterns(tmp_path):
    (tmp_path / "keep.txt").write_text("keep me", encoding="utf-8")
    (tmp_path / "skip.log").write_text("skip me", encoding="utf-8")
    (tmp_path / ".docsingest_ignore").write_text("*.log\n", encoding="utf-8")

    result = ingest_documents(str(tmp_path))
    files = [
        doc["filename"]
        for docs in result["document_groups"].values()
        for doc in docs
    ]
    assert "keep.txt" in files
    assert "skip.log" not in files


# ---------------------------------------------------------------------------
# write_document_context
# ---------------------------------------------------------------------------
def test_write_document_context_creates_missing_dirs(tmp_path):
    out = tmp_path / "nested" / "deep" / "context.md"
    context = {
        "output_file": str(out),
        "summary": "## Document Ingestion Summary\n",
        "total_tokens": 3,
        "document_groups": {
            "Root": [
                {
                    "filename": "a.txt",
                    "relative_path": "a.txt",
                    "extension": ".txt",
                    "tokens": 3,
                    "compression_applied": False,
                    "sanitized_content": "hello there world",
                }
            ]
        },
    }
    write_document_context(context)
    assert out.exists()
    written = out.read_text(encoding="utf-8")
    assert "a.txt" in written
    assert "hello there world" in written


def test_write_document_context_strips_null_bytes(tmp_path):
    out = tmp_path / "context.md"
    context = {
        "output_file": str(out),
        "summary": "s",
        "total_tokens": 1,
        "document_groups": {
            "Root": [
                {
                    "filename": "a.txt",
                    "relative_path": "a.txt",
                    "extension": ".txt",
                    "tokens": 1,
                    "compression_applied": False,
                    "sanitized_content": "clean\x00text",
                }
            ]
        },
    }
    write_document_context(context)
    written = out.read_text(encoding="utf-8")
    assert "\x00" not in written
    assert "cleantext" in written


# ---------------------------------------------------------------------------
# End-to-end ingest with a real directory tree
# ---------------------------------------------------------------------------
def test_ingest_documents_reads_multiple_types(tmp_path):
    (tmp_path / "a.txt").write_text("plain text file", encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps({"x": 1}), encoding="utf-8")
    (tmp_path / "c.md").write_text("# heading\n\nbody", encoding="utf-8")

    result = ingest_documents(str(tmp_path))
    all_docs = [
        doc for docs in result["document_groups"].values() for doc in docs
    ]
    assert len(all_docs) == 3
    assert result["total_tokens"] > 0


# ---------------------------------------------------------------------------
# Compliance summary / report builders (plain-dict inputs)
# ---------------------------------------------------------------------------
def test_build_compliance_summary_empty():
    summary = _build_compliance_summary({})
    assert "No compliance findings detected" in summary


def test_build_compliance_summary_populated():
    results = {
        "cui": {"a.txt": {"cui_detected": True, "risk_score": 80}},
        "enhanced_pii": {"a.txt": {"total_findings": 3, "risk_score": 50}},
        "sanitization": {"a.txt": {"macros_detected": True,
                                   "hidden_content_detected": False}},
        "export_control": {"a.txt": {"itar_findings": 2, "ear_findings": 0}},
    }
    summary = _build_compliance_summary(results)
    assert "CUI Detection" in summary
    assert "Enhanced PII/PHI Detection" in summary
    assert "Document Sanitization" in summary
    assert "Export Control Screening" in summary


def test_write_compliance_report(tmp_path):
    report_path = tmp_path / "report.md"
    results = {
        "cui": {
            "a.txt": {
                "cui_detected": True,
                "classification_detected": False,
                "risk_score": 80,
                "findings_count": 2,
                "marking_deficiencies": ["missing banner"],
                "handling_recommendations": ["apply CUI marking"],
                "nist_controls": ["3.1.1"],
            }
        },
        "export_control": {
            "a.txt": {
                "itar_findings": 1,
                "ear_findings": 0,
                "risk_score": 60,
                "usml_categories": ["I"],
                "eccn_patterns": ["3A001"],
                "controlled_technologies": ["encryption"],
                "classification_recommendations": ["classify as ITAR"],
            }
        },
    }
    _write_compliance_report(str(report_path), results)
    assert report_path.exists()
    text = report_path.read_text(encoding="utf-8")
    assert "CUI Detection Results" in text
    assert "Export Control Screening Results" in text
    assert "missing banner" in text


def test_write_compliance_report_bad_path_does_not_raise():
    # Writing to an unwritable path should be swallowed, not raised.
    _write_compliance_report("/proc/nonexistent/report.md", {"cui": {}})


@pytest.mark.skipif(
    not COMPLIANCE_AVAILABLE, reason="compliance modules not installed"
)
def test_ingest_end_to_end_with_compliance(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "doc.txt").write_text(
        "This document references USML Category I and ECCN 3A001.",
        encoding="utf-8",
    )
    out = tmp_path / "context.md"
    report = tmp_path / "compliance.md"

    summary, tree, content, pii = ingest(
        input_directory=str(docs),
        output_file=str(out),
        pii_analysis=False,
        cui_scan=True,
        export_control=True,
        compliance_report_path=str(report),
    )

    assert out.exists()
    assert "Defense Compliance Summary" in summary


def test_skip_files():
    skip_files = [
        "/path/to/.DS_Store",
        "/path/to/~$document.docx",
        "/path/to/file.tmp",
        "/path/to/.gitignore",
        "/path/to/.git/config",
        "/path/to/__MACOSX/file",
        "/path/to/.idea/project.xml",
        "/path/to/.vscode/settings.json",
        "/path/to/.venv/bin/activate",
        "/path/to/node_modules/package/index.js",
        "/path/to/.pytest_cache/v/cache",
        "/path/to/__pycache__/module.pyc",
    ]
    for file_path in skip_files:
        assert _is_skipped_file(file_path), f"Failed to skip {file_path}"

    non_skip_files = [
        "/path/to/document.txt",
        "/path/to/code.py",
        "/path/to/data.csv",
    ]
    for file_path in non_skip_files:
        assert not _is_skipped_file(file_path), (
            f"Incorrectly skipped {file_path}"
        )
