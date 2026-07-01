import json

import pytest

from docsingest.ingest import (
    _build_compliance_summary,
    _get_text_extractor,
    _write_compliance_report,
    extract_text_from_csv,
    extract_text_from_docx,
    extract_text_from_json,
    extract_text_from_markdown,
    extract_text_from_pdf,
    extract_text_from_xml,
    ingest,
    ingest_documents,
    load_ignore_patterns,
    semantic_compress_text,
    write_document_context,
)
from docsingest.tree_generator import _is_skipped_file


# ---------------------------------------------------------------------------
# End-to-end ingest
# ---------------------------------------------------------------------------
def test_ingest_directory(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "doc.txt").write_text("Hello world. This is a document.")
    (input_dir / "data.csv").write_text("a,b\n1,2\n")
    output_file = tmp_path / "out.md"

    summary, tree, content, pii = ingest(
        input_directory=str(input_dir),
        agent_prompt="Test Compliance Officer",
        output_file=str(output_file),
        pii_analysis=False,
    )

    assert "- **Total Files Processed**: 2" in summary
    assert "- **Total Tokens**:" in summary
    assert len(tree.split("\n")) > 0
    assert output_file.exists()
    assert "Document Ingestion Report" in output_file.read_text()
    assert isinstance(content, dict)
    assert pii == {}


def test_empty_directory(tmp_path):
    input_dir = tmp_path / "empty"
    input_dir.mkdir()

    summary, _tree, _content, _pii = ingest(
        input_directory=str(input_dir),
        pii_analysis=False,
        output_file=str(tmp_path / "out.md"),
    )

    assert "- **Total Files Processed**: 0" in summary


# ---------------------------------------------------------------------------
# Bad / missing input handling
# ---------------------------------------------------------------------------
def test_ingest_missing_directory_raises(tmp_path):
    missing = tmp_path / "does_not_exist"
    with pytest.raises(FileNotFoundError):
        ingest(
            input_directory=str(missing),
            pii_analysis=False,
            output_file=str(tmp_path / "out.md"),
        )


def test_ingest_file_as_directory_raises(tmp_path):
    a_file = tmp_path / "a.txt"
    a_file.write_text("not a directory")
    with pytest.raises(NotADirectoryError):
        ingest(
            input_directory=str(a_file),
            pii_analysis=False,
            output_file=str(tmp_path / "out.md"),
        )


def test_ingest_documents_missing_directory_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        ingest_documents(str(tmp_path / "nope"))


def test_output_nested_directory_is_created(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "doc.txt").write_text("some content here")
    nested_out = tmp_path / "a" / "b" / "c" / "out.md"

    ingest(
        input_directory=str(input_dir),
        pii_analysis=False,
        output_file=str(nested_out),
    )

    assert nested_out.exists()


def test_write_document_context_default_output(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write_document_context({"summary": "s", "document_groups": {}, "total_tokens": 0})
    assert (tmp_path / "document_context.md").exists()


def test_write_document_context_none_output(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # output_file explicitly None should fall back to the default name.
    write_document_context(
        {"output_file": None, "summary": "s", "document_groups": {}, "total_tokens": 0}
    )
    assert (tmp_path / "document_context.md").exists()


# ---------------------------------------------------------------------------
# Text extractors
# ---------------------------------------------------------------------------
def test_get_text_extractor_by_extension():
    assert _get_text_extractor("a.txt") is not None
    assert _get_text_extractor("a.MD") is not None  # case-insensitive
    assert _get_text_extractor("a.csv") is not None
    assert _get_text_extractor("a.unknown") is None
    # hidden files are skipped
    assert _get_text_extractor(".hidden.txt") is None


def test_extract_text_from_txt_and_markdown(tmp_path):
    txt = tmp_path / "a.txt"
    txt.write_text("plain text line")
    assert "plain text line" in _get_text_extractor("a.txt")(str(txt))

    md = tmp_path / "b.md"
    md.write_text("# Heading\nbody")
    assert "Heading" in extract_text_from_markdown(str(md))


def test_extract_text_from_csv(tmp_path):
    csv_file = tmp_path / "d.csv"
    csv_file.write_text("name,age\nAlice,30\n")
    out = extract_text_from_csv(str(csv_file))
    assert "Alice" in out and "name,age" in out


def test_extract_text_from_json(tmp_path):
    j = tmp_path / "d.json"
    j.write_text(json.dumps({"k": "v"}))
    out = extract_text_from_json(str(j))
    assert '"k": "v"' in out


def test_extract_text_from_json_invalid_returns_error(tmp_path):
    j = tmp_path / "bad.json"
    j.write_text("{not valid json")
    out = extract_text_from_json(str(j))
    assert "Error extracting text" in out


def test_extract_text_from_xml(tmp_path):
    x = tmp_path / "d.xml"
    x.write_text("<root><a>hello</a><b>world</b></root>")
    out = extract_text_from_xml(str(x))
    assert "hello" in out and "world" in out


def test_extract_text_from_xml_invalid_returns_error(tmp_path):
    x = tmp_path / "bad.xml"
    x.write_text("<root><unclosed>")
    out = extract_text_from_xml(str(x))
    assert "Error extracting text" in out


def test_extract_text_missing_file_returns_error():
    # Binary extractors should degrade gracefully on missing files.
    assert "Error extracting text" in extract_text_from_docx("/no/such/file.docx")
    assert "Error extracting text" in extract_text_from_pdf("/no/such/file.pdf")


# ---------------------------------------------------------------------------
# Semantic compression
# ---------------------------------------------------------------------------
def test_semantic_compress_empty_and_short():
    assert semantic_compress_text("") == ""
    # <= 2 sentences returns unchanged
    assert semantic_compress_text("Only one sentence here.") == "Only one sentence here."


def test_semantic_compress_clamps_level():
    text = "First sentence. Second sentence. Third one. Fourth here. Fifth line."
    # level >= 1.0 returns full text
    assert semantic_compress_text(text, 1.5) == text
    # negative level is clamped to 0 and still keeps at least 2 sentences
    compressed = semantic_compress_text(text, -1.0)
    assert compressed  # non-empty
    assert len(compressed) <= len(text) + len(" ... [Compressed]")


def test_semantic_compress_reduces_length():
    sentences = " ".join(f"Sentence number {i} with unique words {i}." for i in range(10))
    compressed = semantic_compress_text(sentences, 0.3)
    assert "[Compressed]" in compressed
    assert len(compressed) < len(sentences)


def test_ingest_with_compression(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    body = " ".join(f"Distinct sentence {i} here." for i in range(8))
    (input_dir / "doc.txt").write_text(body)

    summary, _tree, content, _pii = ingest(
        input_directory=str(input_dir),
        pii_analysis=False,
        output_file=str(tmp_path / "out.md"),
        compress_content=True,
        compression_level=0.3,
    )
    assert "Compression**: Enabled" in summary
    docs = content["Root"]
    assert docs[0]["compression_applied"] is True


# ---------------------------------------------------------------------------
# Ignore patterns
# ---------------------------------------------------------------------------
def test_load_ignore_patterns(tmp_path):
    (tmp_path / ".docsingest_ignore").write_text(
        "# comment\n*.log\n\nsecret.txt\n"
    )
    patterns = load_ignore_patterns(str(tmp_path))
    assert "*.log" in patterns
    assert "secret.txt" in patterns
    assert not any(p.startswith("#") for p in patterns)


def test_load_ignore_patterns_no_file(tmp_path):
    assert load_ignore_patterns(str(tmp_path)) == []


def test_ingest_respects_ignore_patterns(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "keep.txt").write_text("keep me")
    (input_dir / "skip.log").write_text("ignore me")
    (input_dir / ".docsingest_ignore").write_text("*.log\n")

    summary, _tree, content, _pii = ingest(
        input_directory=str(input_dir),
        pii_analysis=False,
        output_file=str(tmp_path / "out.md"),
    )
    names = [d["filename"] for docs in content.values() for d in docs]
    assert "keep.txt" in names
    assert "skip.log" not in names


# ---------------------------------------------------------------------------
# File skipping (kept from original suite)
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Compliance pipeline / reporting
# ---------------------------------------------------------------------------
def test_build_compliance_summary_empty():
    out = _build_compliance_summary({})
    assert "No compliance findings detected" in out


def test_build_compliance_summary_with_findings():
    results = {
        "cui": {"a.txt": {"cui_detected": True, "risk_score": 80}},
        "enhanced_pii": {"a.txt": {"total_findings": 3, "risk_score": 60}},
        "sanitization": {"a.txt": {"macros_detected": True, "hidden_content_detected": False}},
        "export_control": {"a.txt": {"itar_findings": 2, "ear_findings": 0}},
    }
    out = _build_compliance_summary(results)
    assert "CUI Detection" in out
    assert "Enhanced PII/PHI Detection" in out
    assert "Document Sanitization" in out
    assert "Export Control Screening" in out


def test_write_compliance_report(tmp_path):
    results = {
        "cui": {
            "a.txt": {
                "cui_detected": True,
                "classification_detected": False,
                "risk_score": 80,
                "findings_count": 2,
                "marking_deficiencies": ["missing banner"],
                "handling_recommendations": ["mark CUI"],
                "nist_controls": ["AC-1"],
            }
        },
        "enhanced_pii": {
            "a.txt": {
                "total_findings": 1,
                "risk_score": 50,
                "detections_by_category": {"ssn": 1},
                "detections_by_regulation": {"HIPAA": 1},
                "remediation_actions": ["redact"],
            }
        },
        "export_control": {
            "a.txt": {
                "itar_findings": 1,
                "ear_findings": 0,
                "risk_score": 40,
                "usml_categories": ["I"],
                "eccn_patterns": ["9E003"],
                "controlled_technologies": ["gyroscope"],
                "classification_recommendations": ["review"],
            }
        },
    }
    report_path = tmp_path / "report.md"
    _write_compliance_report(str(report_path), results)
    text = report_path.read_text()
    assert "Defense Compliance Report" in text
    assert "CUI Detection Results" in text
    assert "Export Control Screening Results" in text


def test_ingest_defense_mode_end_to_end(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "doc.txt").write_text(
        "CONTROLLED UNCLASSIFIED INFORMATION\n"
        "This document references ITAR and USML Category I hardware.\n"
        "Employee SSN: 123-45-6789, email jane@example.com.\n"
    )
    output = tmp_path / "out.md"
    report = tmp_path / "compliance.md"
    audit = tmp_path / "audit.jsonl"

    summary, _tree, _content, _pii = ingest(
        input_directory=str(input_dir),
        output_file=str(output),
        pii_analysis=False,
        cui_scan=True,
        sanitize=True,
        export_control=True,
        enhanced_pii=True,
        audit_log_path=str(audit),
        compliance_report_path=str(report),
    )

    assert output.exists()
    assert report.exists()
    assert audit.exists()
    assert "Defense Compliance Summary" in summary
