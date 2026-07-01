"""Extended tests for docsingest.ingest.

Focuses on the previously under-covered core ingestion pipeline: text
extractors (including malformed / missing files), semantic compression edge
cases, ignore-pattern loading, extractor selection, the markdown writer, and
end-to-end ``ingest`` behaviour with bad / missing input.
"""

import json
import os

import pytest

from docsingest.ingest import (
    extract_text_from_csv,
    extract_text_from_docx,
    extract_text_from_json,
    extract_text_from_markdown,
    extract_text_from_pdf,
    extract_text_from_xlsx,
    extract_text_from_xml,
    _build_compliance_summary,
    _extract_text_from_txt,
    _get_text_extractor,
    _write_compliance_report,
    ingest,
    ingest_documents,
    load_ignore_patterns,
    semantic_compress_text,
    write_document_context,
)


# ---------------------------------------------------------------------------
# Bad / missing input handling
# ---------------------------------------------------------------------------
def test_ingest_documents_missing_directory_raises():
    with pytest.raises(FileNotFoundError):
        ingest_documents("/definitely/does/not/exist/xyz")


def test_ingest_documents_file_instead_of_directory_raises(tmp_path):
    a_file = tmp_path / "a.txt"
    a_file.write_text("hello")
    with pytest.raises(NotADirectoryError):
        ingest_documents(str(a_file))


def test_ingest_missing_directory_propagates(tmp_path):
    with pytest.raises(FileNotFoundError):
        ingest(
            input_directory=str(tmp_path / "nope"),
            output_file=str(tmp_path / "out.md"),
            pii_analysis=False,
        )


# ---------------------------------------------------------------------------
# Text extractors
# ---------------------------------------------------------------------------
def test_extract_txt_roundtrip(tmp_path):
    f = tmp_path / "note.txt"
    f.write_text("line one\nline two\n")
    assert _extract_text_from_txt(str(f)) == "line one\nline two\n"


def test_extract_txt_missing_file_returns_error_marker():
    result = _extract_text_from_txt("/no/such/file.txt")
    assert result.startswith("[Error extracting text from")


def test_extract_markdown_missing_file_returns_error_marker():
    result = extract_text_from_markdown("/no/such/file.md")
    assert result.startswith("[Error extracting text from")


def test_extract_json_valid(tmp_path):
    f = tmp_path / "data.json"
    f.write_text(json.dumps({"b": 2, "a": 1}))
    out = extract_text_from_json(str(f))
    assert '"a": 1' in out and '"b": 2' in out


def test_extract_json_malformed_returns_error_marker(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("{not valid json,,,}")
    result = extract_text_from_json(str(f))
    assert result.startswith("[Error extracting text from")


def test_extract_csv(tmp_path):
    f = tmp_path / "data.csv"
    f.write_text("a,b\n1,2\n3,4\n")
    out = extract_text_from_csv(str(f))
    assert "a,b" in out
    assert "1,2" in out


def test_extract_xml_valid(tmp_path):
    f = tmp_path / "doc.xml"
    f.write_text("<root><child>hello</child><child>world</child></root>")
    out = extract_text_from_xml(str(f))
    assert "hello" in out and "world" in out


def test_extract_xml_malformed_returns_error_marker(tmp_path):
    f = tmp_path / "bad.xml"
    f.write_text("<root><unclosed></root>")
    result = extract_text_from_xml(str(f))
    assert result.startswith("[Error extracting text from")


# ---------------------------------------------------------------------------
# Extractor selection
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "filename,expected",
    [
        ("report.txt", True),
        ("REPORT.TXT", True),  # case-insensitive extension
        ("data.csv", True),
        ("notes.md", True),
        ("payload.json", True),
        ("archive.zip", False),  # unsupported
        ("nofileextension", False),
        (".hidden.txt", False),  # hidden files skipped
    ],
)
def test_get_text_extractor(filename, expected):
    assert (_get_text_extractor(filename) is not None) is expected


# ---------------------------------------------------------------------------
# Semantic compression
# ---------------------------------------------------------------------------
def test_compress_empty_string_returned_unchanged():
    assert semantic_compress_text("", 0.5) == ""


def test_compress_level_one_returns_original():
    text = "One. Two. Three. Four. Five."
    assert semantic_compress_text(text, 1.0) == text


def test_compress_few_sentences_returns_original():
    text = "Only one sentence here."
    assert semantic_compress_text(text, 0.1) == text


def test_compress_reduces_long_text():
    sentences = [f"Sentence number {i} has some unique words here." for i in range(10)]
    text = " ".join(sentences)
    compressed = semantic_compress_text(text, 0.3)
    assert "[Compressed]" in compressed
    assert len(compressed) < len(text)


def test_compress_clamps_out_of_range_level():
    text = "A cat sat. A dog ran fast. A bird flew high. Fish swim deep here."
    # Negative level clamps to 0.0 -> keeps a minimum of 2 sentences.
    out = semantic_compress_text(text, -3.0)
    assert isinstance(out, str) and out


# ---------------------------------------------------------------------------
# Ignore patterns
# ---------------------------------------------------------------------------
def test_load_ignore_patterns_absent(tmp_path):
    assert load_ignore_patterns(str(tmp_path)) == []


def test_load_ignore_patterns_skips_comments_and_blanks(tmp_path):
    (tmp_path / ".docsingest_ignore").write_text(
        "# a comment\n\n*.log\n  secret.txt  \n"
    )
    patterns = load_ignore_patterns(str(tmp_path))
    assert "*.log" in patterns
    assert "secret.txt" in patterns
    assert not any(p.startswith("#") for p in patterns)


def test_ingest_documents_applies_ignore_patterns(tmp_path):
    (tmp_path / "keep.txt").write_text("keep me")
    (tmp_path / "skip.log").write_text("skip me")
    (tmp_path / ".docsingest_ignore").write_text("*.log\n")

    result = ingest_documents(str(tmp_path))
    names = [
        doc["filename"] for docs in result["document_groups"].values() for doc in docs
    ]
    assert "keep.txt" in names
    assert "skip.log" not in names


# ---------------------------------------------------------------------------
# write_document_context
# ---------------------------------------------------------------------------
def test_write_document_context(tmp_path):
    out = tmp_path / "context.md"
    ctx = {
        "output_file": str(out),
        "summary": "## Summary\n- **Total Files**: 1\n",
        "total_tokens": 5,
        "document_groups": {
            "Root": [
                {
                    "filename": "a.txt",
                    "relative_path": "a.txt",
                    "extension": ".txt",
                    "sanitized_content": "hello\x00 world",
                    "tokens": 5,
                    "compression_applied": False,
                }
            ]
        },
    }
    write_document_context(ctx)
    written = out.read_text()
    assert "# Document Ingestion Report" in written
    assert "a.txt" in written
    # Null bytes stripped from content.
    assert "\x00" not in written


# ---------------------------------------------------------------------------
# End-to-end ingest
# ---------------------------------------------------------------------------
def test_ingest_end_to_end_counts_files(tmp_path):
    src = tmp_path / "docs"
    src.mkdir()
    (src / "a.txt").write_text("The quick brown fox jumps over the lazy dog.")
    (src / "b.md").write_text("# Title\n\nSome markdown content.")
    sub = src / "nested"
    sub.mkdir()
    (sub / "c.csv").write_text("x,y\n1,2\n")

    out = tmp_path / "out.md"
    summary, tree, content_groups, pii = ingest(
        input_directory=str(src),
        output_file=str(out),
        pii_analysis=False,
    )

    total = sum(len(docs) for docs in content_groups.values())
    assert total == 3
    assert "- **Total Files Processed**: 3" in summary
    assert os.path.exists(out)
    assert pii == {}


def test_ingest_end_to_end_with_compliance(tmp_path):
    src = tmp_path / "docs"
    src.mkdir()
    (src / "sensitive.txt").write_text(
        "CUI//SP-PRVCY\n"
        "This document contains ITAR controlled technical data.\n"
        "Employee SSN: 123-45-6789, email jane.doe@example.com.\n"
        "ECCN 3A001 applies to this encryption hardware."
    )
    out = tmp_path / "out.md"
    report = tmp_path / "compliance.md"
    summary, tree, groups, _ = ingest(
        input_directory=str(src),
        output_file=str(out),
        pii_analysis=False,
        cui_scan=True,
        sanitize=True,
        export_control=True,
        enhanced_pii=True,
        compliance_report_path=str(report),
    )
    assert "Defense Compliance Summary" in summary
    assert os.path.exists(report)
    body = report.read_text()
    assert body.startswith("# Defense Compliance Report")


# ---------------------------------------------------------------------------
# Office / PDF extractors with real files
# ---------------------------------------------------------------------------
def test_extract_docx(tmp_path):
    docx = pytest.importorskip("docx")
    path = tmp_path / "doc.docx"
    d = docx.Document()
    d.add_paragraph("First paragraph.")
    d.add_paragraph("Second paragraph.")
    d.save(str(path))
    out = extract_text_from_docx(str(path))
    assert "First paragraph." in out
    assert "Second paragraph." in out


def test_extract_docx_missing_file_returns_error_marker():
    assert extract_text_from_docx("/no/such.docx").startswith(
        "[Error extracting text from"
    )


def test_extract_xlsx(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    path = tmp_path / "book.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Name", "Score"])
    ws.append(["Alice", 42])
    wb.save(str(path))
    out = extract_text_from_xlsx(str(path))
    assert "Name" in out and "Alice" in out and "42" in out


def test_extract_xlsx_missing_file_returns_error_marker():
    assert extract_text_from_xlsx("/no/such.xlsx").startswith(
        "[Error extracting text from"
    )


def test_extract_pdf_missing_file_returns_error_marker():
    assert extract_text_from_pdf("/no/such.pdf").startswith(
        "[Error extracting text from"
    )


# ---------------------------------------------------------------------------
# Compliance report / summary builders
# ---------------------------------------------------------------------------
def _sample_compliance_results():
    return {
        "cui": {
            "a.txt": {
                "cui_detected": True,
                "classification_detected": False,
                "risk_score": 40,
                "findings_count": 2,
                "marking_deficiencies": ["missing banner"],
                "handling_recommendations": ["handle carefully"],
                "nist_controls": ["3.1.1"],
                "summary": "s",
            }
        },
        "enhanced_pii": {
            "a.txt": {
                "pii_detected": True,
                "total_findings": 3,
                "risk_score": 50,
                "detections_by_category": {"ssn": 1},
                "detections_by_regulation": {"HIPAA": 1},
                "remediation_actions": ["redact"],
                "nist_controls": ["SI-4"],
                "summary": "s",
            }
        },
        "sanitization": {
            "a.txt": {
                "findings_count": 1,
                "risk_score": 10,
                "findings_by_type": {"macro": 1},
                "findings_by_severity": {},
                "macros_detected": True,
                "hidden_content_detected": False,
                "embedded_files": [],
                "metadata_stripped": {"author": "x"},
                "sha256": "abc",
                "summary": "s",
            }
        },
        "export_control": {
            "a.txt": {
                "export_controlled": True,
                "itar_findings": 2,
                "ear_findings": 1,
                "risk_score": 60,
                "usml_categories": ["I"],
                "eccn_patterns": ["3A001"],
                "controlled_technologies": ["encryption"],
                "classification_recommendations": ["classify"],
                "nist_controls": [],
                "summary": "s",
            }
        },
    }


def test_build_compliance_summary_populated():
    summary = _build_compliance_summary(_sample_compliance_results())
    assert "CUI Detection" in summary
    assert "Enhanced PII/PHI Detection" in summary
    assert "Document Sanitization" in summary
    assert "Export Control Screening" in summary


def test_build_compliance_summary_empty():
    summary = _build_compliance_summary({})
    assert "No compliance findings detected" in summary


def test_write_compliance_report(tmp_path):
    path = tmp_path / "report.md"
    _write_compliance_report(str(path), _sample_compliance_results())
    body = path.read_text()
    assert "# Defense Compliance Report" in body
    assert "CUI Detection Results" in body
    assert "Enhanced PII/PHI Detection Results" in body
    assert "Document Sanitization Results" in body
    assert "Export Control Screening Results" in body


def test_ingest_with_compression(tmp_path):
    src = tmp_path / "docs"
    src.mkdir()
    long_text = " ".join(
        f"Distinct sentence {i} carrying meaningful content." for i in range(12)
    )
    (src / "long.txt").write_text(long_text)

    out = tmp_path / "out.md"
    summary, tree, groups, _ = ingest(
        input_directory=str(src),
        output_file=str(out),
        pii_analysis=False,
        compress_content=True,
        compression_level=0.3,
    )
    doc = next(iter(groups.values()))[0]
    assert doc["compression_applied"] is True
