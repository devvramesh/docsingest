import json
import os

import pytest

from docsingest import ingest
from docsingest.ingest import (
    _get_text_extractor,
    extract_text_from_csv,
    extract_text_from_json,
    extract_text_from_markdown,
    extract_text_from_xml,
    ingest_documents,
    load_ignore_patterns,
    semantic_compress_text,
    write_document_context,
    _build_compliance_summary,
    _extract_text_from_txt,
)
from docsingest.tree_generator import _is_skipped_file, generate_document_tree


@pytest.fixture
def sample_docs(tmp_path):
    """Create a small directory tree with a few document types."""
    (tmp_path / "notes.txt").write_text("Hello world. This is a plain text file.")
    (tmp_path / "readme.md").write_text("# Title\n\nSome markdown content.")
    (tmp_path / "data.csv").write_text("name,age\nAlice,30\nBob,25\n")
    (tmp_path / "config.json").write_text(json.dumps({"key": "value", "n": 1}))
    (tmp_path / "doc.xml").write_text("<root><child>text</child></root>")
    sub = tmp_path / "subdir"
    sub.mkdir()
    (sub / "nested.txt").write_text("Nested file content.")
    return tmp_path


def test_ingest_directory(sample_docs, tmp_path):
    output_file = str(tmp_path / "out" / "report.md")
    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    summary, tree, content, pii_reports = ingest(
        input_directory=str(sample_docs),
        agent_prompt="Test Compliance Officer",
        output_file=output_file,
        pii_analysis=False,
    )

    assert "- **Total Files Processed**:" in summary
    assert "- **Total Tokens**:" in summary
    assert len(tree.split("\n")) > 0
    assert os.path.exists(output_file)
    # content is grouped by directory
    assert isinstance(content, dict)
    all_files = [d["filename"] for docs in content.values() for d in docs]
    assert "notes.txt" in all_files
    assert "nested.txt" in all_files


def test_empty_directory(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()

    summary, tree, content, pii_reports = ingest(
        input_directory=str(empty), pii_analysis=False
    )

    assert "- **Total Files Processed**: 0" in summary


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
        assert not _is_skipped_file(file_path), f"Incorrectly skipped {file_path}"


# --- Text extractor tests -------------------------------------------------


def test_extract_txt(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("line one\nline two")
    assert _extract_text_from_txt(str(p)) == "line one\nline two"


def test_extract_txt_missing_file():
    # Non-existent file returns an error placeholder rather than raising.
    result = _extract_text_from_txt("/no/such/file.txt")
    assert result.startswith("[Error extracting text")


def test_extract_markdown(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("# Heading\ntext")
    assert "Heading" in extract_text_from_markdown(str(p))


def test_extract_csv(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("a,b\n1,2\n")
    out = extract_text_from_csv(str(p))
    assert "a,b" in out
    assert "1,2" in out


def test_extract_json(tmp_path):
    p = tmp_path / "a.json"
    p.write_text(json.dumps({"x": 1}))
    out = extract_text_from_json(str(p))
    assert '"x": 1' in out


def test_extract_json_invalid(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{not valid json")
    out = extract_text_from_json(str(p))
    assert out.startswith("[Error extracting text")


def test_extract_xml(tmp_path):
    p = tmp_path / "a.xml"
    p.write_text("<root><a>hello</a><b>world</b></root>")
    out = extract_text_from_xml(str(p))
    assert "hello" in out
    assert "world" in out


def test_extract_docx(tmp_path):
    docx = pytest.importorskip("docx")
    p = tmp_path / "a.docx"
    doc = docx.Document()
    doc.add_paragraph("First paragraph")
    doc.add_paragraph("Second paragraph")
    doc.save(str(p))
    from docsingest.ingest import extract_text_from_docx

    out = extract_text_from_docx(str(p))
    assert "First paragraph" in out
    assert "Second paragraph" in out


def test_extract_xlsx(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    p = tmp_path / "a.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Header1", "Header2"])
    ws.append(["val1", "val2"])
    wb.save(str(p))
    from docsingest.ingest import extract_text_from_xlsx

    out = extract_text_from_xlsx(str(p))
    assert "Header1" in out
    assert "val2" in out


# --- _get_text_extractor --------------------------------------------------


@pytest.mark.parametrize(
    "filename,expected",
    [
        ("a.txt", True),
        ("a.md", True),
        ("a.csv", True),
        ("a.json", True),
        ("a.xml", True),
        ("a.docx", True),
        ("a.xlsx", True),
        ("a.pdf", True),
        ("a.pptx", True),
        ("a.unknownext", False),
        (".hidden.txt", False),
    ],
)
def test_get_text_extractor(filename, expected):
    extractor = _get_text_extractor(filename)
    assert (extractor is not None) == expected


def test_get_text_extractor_case_insensitive():
    assert _get_text_extractor("REPORT.TXT") is not None


# --- semantic compression -------------------------------------------------


def test_compress_empty_text():
    assert semantic_compress_text("") == ""


def test_compress_level_one_returns_original():
    text = "Sentence one. Sentence two. Sentence three."
    assert semantic_compress_text(text, 1.0) == text


def test_compress_short_text_returned_whole():
    # Two or fewer sentences are returned unchanged.
    text = "Only one sentence here."
    assert semantic_compress_text(text, 0.5) == text


def test_compress_reduces_sentences():
    sentences = [
        "The quick brown fox jumps over the lazy dog near the river.",
        "Machine learning models require substantial training data.",
        "Compliance screening detects sensitive information automatically.",
        "The weather today is sunny with a light breeze.",
        "Federal regulations mandate strict data handling procedures.",
    ]
    text = " ".join(sentences)
    compressed = semantic_compress_text(text, 0.4)
    assert "[Compressed]" in compressed
    assert len(compressed) < len(text)


def test_compress_clamps_negative_level():
    text = "One. Two. Three. Four. Five."
    # Negative level is clamped; should still return a string.
    out = semantic_compress_text(text, -0.5)
    assert isinstance(out, str)


# --- ignore patterns ------------------------------------------------------


def test_load_ignore_patterns_absent(tmp_path):
    assert load_ignore_patterns(str(tmp_path)) == []


def test_load_ignore_patterns(tmp_path):
    (tmp_path / ".docsingest_ignore").write_text("# comment\n*.log\n\nsecret.txt\n")
    patterns = load_ignore_patterns(str(tmp_path))
    assert "*.log" in patterns
    assert "secret.txt" in patterns
    assert all(not p.startswith("#") for p in patterns)


def test_ingest_documents_respects_ignore(tmp_path):
    (tmp_path / "keep.txt").write_text("keep me")
    (tmp_path / "skip.log").write_text("ignore me")
    (tmp_path / ".docsingest_ignore").write_text("*.log\n")

    result = ingest_documents(str(tmp_path))
    files = [d["filename"] for docs in result["document_groups"].values() for d in docs]
    assert "keep.txt" in files
    assert "skip.log" not in files


def test_ingest_documents_with_compression(tmp_path):
    long_text = " ".join(
        f"This is meaningful sentence number {i} about compliance." for i in range(10)
    )
    (tmp_path / "big.txt").write_text(long_text)
    result = ingest_documents(
        str(tmp_path), compress_content=True, compression_level=0.3
    )
    docs = [d for grp in result["document_groups"].values() for d in grp]
    assert docs[0]["compression_applied"] is True


# --- write_document_context ----------------------------------------------


def test_write_document_context(tmp_path):
    out = tmp_path / "report.md"
    ctx = {
        "output_file": str(out),
        "summary": "## Document Ingestion Summary\n- **Total Files Processed**: 1\n",
        "total_tokens": 5,
        "document_groups": {
            "Root": [
                {
                    "filename": "a.txt",
                    "relative_path": "a.txt",
                    "extension": ".txt",
                    "tokens": 5,
                    "compression_applied": False,
                    "sanitized_content": "hello world",
                }
            ]
        },
    }
    write_document_context(ctx)
    text = out.read_text()
    assert "# Document Ingestion Report" in text
    assert "a.txt" in text
    assert "hello world" in text


def test_write_document_context_strips_null_bytes(tmp_path):
    out = tmp_path / "report.md"
    ctx = {
        "output_file": str(out),
        "summary": "Total Files: 1",
        "total_tokens": 1,
        "document_groups": {
            "Root": [
                {
                    "filename": "n.txt",
                    "relative_path": "n.txt",
                    "extension": ".txt",
                    "tokens": 1,
                    "compression_applied": False,
                    "sanitized_content": "abc\x00def",
                }
            ]
        },
    }
    write_document_context(ctx)
    text = out.read_text()
    assert "\x00" not in text
    assert "abcdef" in text


# --- compliance summary helper -------------------------------------------


def test_build_compliance_summary_empty():
    out = _build_compliance_summary({})
    assert "No compliance findings detected" in out


def test_build_compliance_summary_with_findings():
    results = {
        "cui": {"a.txt": {"cui_detected": True, "risk_score": 80}},
        "enhanced_pii": {"a.txt": {"total_findings": 3, "risk_score": 60}},
        "sanitization": {
            "a.txt": {"macros_detected": True, "hidden_content_detected": False}
        },
        "export_control": {"a.txt": {"itar_findings": 2, "ear_findings": 0}},
    }
    out = _build_compliance_summary(results)
    assert "CUI Detection" in out
    assert "Enhanced PII/PHI Detection" in out
    assert "Document Sanitization" in out
    assert "Export Control Screening" in out


# --- tree generator -------------------------------------------------------


def test_generate_document_tree(sample_docs):
    tree = generate_document_tree(str(sample_docs))
    assert "notes.txt" in tree
    assert "subdir/" in tree
    assert "nested.txt" in tree


def test_generate_document_tree_skips_git(tmp_path):
    (tmp_path / "real.txt").write_text("x")
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "config").write_text("data")
    tree = generate_document_tree(str(tmp_path))
    assert "real.txt" in tree
    assert "config" not in tree


# --- extractor error paths ------------------------------------------------


def test_extract_pdf_invalid(tmp_path):
    from docsingest.ingest import extract_text_from_pdf

    p = tmp_path / "bad.pdf"
    p.write_text("this is not a real pdf")
    out = extract_text_from_pdf(str(p))
    assert out.startswith("[Error extracting text")


def test_extract_pptx(tmp_path):
    pptx = pytest.importorskip("pptx")
    from docsingest.ingest import extract_text_from_pptx

    p = tmp_path / "a.pptx"
    prs = pptx.Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "Slide Title"
    prs.save(str(p))
    out = extract_text_from_pptx(str(p))
    assert "Slide Title" in out


def test_extract_xls(tmp_path):
    try:
        import xlwt  # noqa: F401
    except ImportError:
        pytest.skip("xlwt not available to author .xls files")
    from docsingest.ingest import extract_text_from_xls

    p = tmp_path / "a.xls"
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Sheet1")
    ws.write(0, 0, "Cell00")
    wb.save(str(p))
    out = extract_text_from_xls(str(p))
    assert "Cell00" in out


# --- validation & end-to-end compliance -----------------------------------


def test_ingest_nonexistent_directory_raises():
    with pytest.raises(NotADirectoryError):
        ingest(input_directory="/no/such/dir", pii_analysis=False)


def test_ingest_full_compliance(tmp_path):
    doc_dir = tmp_path / "docs"
    doc_dir.mkdir()
    (doc_dir / "sensitive.txt").write_text(
        "CUI//SP-PRVCY\n"
        "SSN: 123-45-6789. Email: jane@example.gov.\n"
        "This document references ITAR USML Category IV missile technology "
        "and ECCN 3A001 encryption. Classification: SECRET//NOFORN.\n"
        "<script>alert('x')</script>\n"
        "Visit http://192.168.1.5/exfil\n"
    )
    output = tmp_path / "report.md"
    audit = tmp_path / "audit.jsonl"
    report = tmp_path / "compliance.md"

    summary, tree, content, pii_reports = ingest(
        input_directory=str(doc_dir),
        output_file=str(output),
        pii_analysis=True,
        cui_scan=True,
        sanitize=True,
        export_control=True,
        enhanced_pii=True,
        audit_log_path=str(audit),
        compliance_report_path=str(report),
    )

    assert output.exists()
    assert audit.exists()
    assert report.exists()
    assert "Defense Compliance Summary" in summary
    report_text = report.read_text()
    assert "Defense Compliance Report" in report_text
