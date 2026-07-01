import importlib.util
import json
import os

import pytest

from docsingest import ingest
from docsingest.ingest import (
    _build_compliance_summary,
    _extract_text_from_txt,
    _get_text_extractor,
    _write_compliance_report,
    extract_text_from_csv,
    extract_text_from_json,
    extract_text_from_markdown,
    extract_text_from_pdf,
    extract_text_from_xml,
    ingest_documents,
    load_ignore_patterns,
    semantic_compress_text,
    write_document_context,
)
from docsingest.tree_generator import _is_skipped_file


def _write(path, content, encoding="utf-8"):
    with open(path, "w", encoding=encoding) as f:
        f.write(content)


# ---------------------------------------------------------------------------
# ingest() end-to-end
# ---------------------------------------------------------------------------
def test_ingest_directory(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    _write(str(input_dir / "notes.txt"), "Hello world. This is a test document.")
    _write(str(input_dir / "data.csv"), "a,b\n1,2\n")
    output_file = str(tmp_path / "out" / "test_output.md")

    summary, tree, content, pii_reports = ingest(
        input_directory=str(input_dir),
        agent_prompt="Test Compliance Officer",
        output_file=output_file,
        pii_analysis=False,
    )

    assert "- **Total Files Processed**:" in summary
    assert "- **Total Tokens**:" in summary
    assert len(tree.split("\n")) > 0
    # Parent directory of the output file is created automatically.
    assert os.path.exists(output_file)
    assert isinstance(content, dict)


def test_ingest_empty_directory(tmp_path):
    input_dir = tmp_path / "empty"
    input_dir.mkdir()

    summary, tree, content, pii_reports = ingest(
        input_directory=str(input_dir),
        pii_analysis=False,
        output_file=str(tmp_path / "out.md"),
    )

    assert "- **Total Files Processed**: 0" in summary
    assert content == {}
    assert pii_reports == {}


def test_ingest_nonexistent_directory_returns_empty(tmp_path):
    # Missing input directory should not crash; it yields zero files.
    summary, tree, content, _ = ingest(
        input_directory=str(tmp_path / "does_not_exist"),
        pii_analysis=False,
        output_file=str(tmp_path / "out.md"),
    )
    assert "- **Total Files Processed**: 0" in summary


def test_ingest_compliance_without_modules_defense_mode(tmp_path, monkeypatch):
    import importlib

    ing = importlib.import_module("docsingest.ingest")
    monkeypatch.setattr(ing, "COMPLIANCE_AVAILABLE", False)
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    _write(str(input_dir / "a.txt"), "content")

    with pytest.raises(RuntimeError, match="DEFENSE MODE ERROR"):
        ing.ingest(
            input_directory=str(input_dir),
            pii_analysis=False,
            output_file=str(tmp_path / "out.md"),
            cui_scan=True,
            sanitize=True,
            export_control=True,
            enhanced_pii=True,
        )


COMPLIANCE_AVAILABLE = importlib.util.find_spec("docsingest.compliance") is not None


@pytest.mark.skipif(not COMPLIANCE_AVAILABLE, reason="compliance modules not installed")
def test_ingest_full_compliance_pipeline(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    _write(
        str(input_dir / "sensitive.txt"),
        "CONTROLLED UNCLASSIFIED INFORMATION\n"
        "Patient SSN 123-45-6789, email a@b.com.\n"
        "This document references the F-22 Raptor and ITAR USML Category VIII.\n",
    )
    output = tmp_path / "out.md"
    audit_log = tmp_path / "audit.jsonl"
    report = tmp_path / "compliance_report.md"

    summary, tree, content, pii_reports = ingest(
        input_directory=str(input_dir),
        output_file=str(output),
        pii_analysis=True,
        cui_scan=True,
        sanitize=True,
        export_control=True,
        enhanced_pii=True,
        audit_log_path=str(audit_log),
        compliance_report_path=str(report),
    )

    assert "Defense Compliance Summary" in summary
    assert output.exists()
    assert audit_log.exists()
    assert report.exists()
    assert "Defense Compliance Report" in report.read_text()


def test_build_compliance_summary_empty():
    out = _build_compliance_summary({})
    assert "No compliance findings detected" in out


def test_build_compliance_summary_populated():
    results = {
        "cui": {"a.txt": {"cui_detected": True, "risk_score": 40}},
        "enhanced_pii": {"a.txt": {"total_findings": 3, "risk_score": 55}},
        "sanitization": {"a.txt": {"macros_detected": True, "hidden_content_detected": False}},
        "export_control": {"a.txt": {"itar_findings": 2, "ear_findings": 0}},
    }
    out = _build_compliance_summary(results)
    assert "CUI Detection" in out
    assert "Enhanced PII/PHI Detection" in out
    assert "Document Sanitization" in out
    assert "Export Control Screening" in out


def test_write_compliance_report_populated(tmp_path):
    report_path = tmp_path / "reports" / "compliance.md"
    results = {
        "cui": {
            "a.txt": {
                "cui_detected": True,
                "classification_detected": False,
                "risk_score": 40,
                "findings_count": 2,
                "marking_deficiencies": ["Missing banner"],
                "handling_recommendations": ["Apply CUI marking"],
                "nist_controls": ["AC-3"],
            }
        },
        "enhanced_pii": {
            "a.txt": {
                "total_findings": 3,
                "risk_score": 55,
                "detections_by_category": {"health": 1},
                "detections_by_regulation": {"HIPAA": 1},
                "remediation_actions": ["Redact PHI"],
            }
        },
        "sanitization": {
            "a.txt": {
                "risk_score": 20,
                "macros_detected": True,
                "hidden_content_detected": False,
                "sha256": "abc",
                "findings_by_type": {"macro_script": 1},
                "metadata_stripped": {"author": "jane"},
            }
        },
        "export_control": {
            "a.txt": {
                "itar_findings": 2,
                "ear_findings": 0,
                "risk_score": 60,
                "usml_categories": ["VIII"],
                "eccn_patterns": ["9A004"],
                "controlled_technologies": ["radar"],
                "classification_recommendations": ["Restrict distribution"],
            }
        },
    }
    _write_compliance_report(str(report_path), results)
    text = report_path.read_text()
    assert "CUI Detection Results" in text
    assert "Enhanced PII/PHI Detection Results" in text
    assert "Document Sanitization Results" in text
    assert "Export Control Screening Results" in text
    assert "Missing banner" in text


# ---------------------------------------------------------------------------
# ignore patterns
# ---------------------------------------------------------------------------
def test_load_ignore_patterns_missing_file(tmp_path):
    assert load_ignore_patterns(str(tmp_path)) == []


def test_load_ignore_patterns_skips_comments_and_blank_lines(tmp_path):
    _write(
        str(tmp_path / ".docsingest_ignore"),
        "# top comment\n\n   # indented comment\n*.log\n  *.tmp  \n",
    )
    patterns = load_ignore_patterns(str(tmp_path))
    # Indented comments must be dropped, not treated as patterns.
    assert "*.log" in patterns
    assert "*.tmp" in patterns
    assert not any(p.startswith("#") for p in patterns)


def test_load_ignore_patterns_strips_trailing_slash(tmp_path):
    _write(str(tmp_path / ".docsingest_ignore"), "node_modules/\n.git/\n")
    patterns = load_ignore_patterns(str(tmp_path))
    assert "node_modules" in patterns
    assert ".git" in patterns


def test_ignore_directory_pattern_with_trailing_slash_is_honored(tmp_path):
    # Regression: directory patterns written gitignore-style ("node_modules/")
    # were previously never matched by fnmatch and got ingested anyway.
    input_dir = tmp_path / "input"
    (input_dir / "node_modules").mkdir(parents=True)
    _write(str(input_dir / "keep.txt"), "keep me")
    _write(str(input_dir / "node_modules" / "dep.txt"), "ignore me")
    _write(str(input_dir / ".docsingest_ignore"), "node_modules/\n")

    result = ingest_documents(str(input_dir))
    all_paths = [
        doc["relative_path"]
        for docs in result["document_groups"].values()
        for doc in docs
    ]
    assert "keep.txt" in all_paths
    assert not any("node_modules" in p for p in all_paths)


# ---------------------------------------------------------------------------
# text extractors: bad / missing input
# ---------------------------------------------------------------------------
def test_get_text_extractor_dispatch():
    assert _get_text_extractor("a.txt") is _extract_text_from_txt
    assert _get_text_extractor("a.md") is extract_text_from_markdown
    assert _get_text_extractor("a.CSV") is extract_text_from_csv
    assert _get_text_extractor("noext") is None
    assert _get_text_extractor("archive.zip") is None
    # Hidden/system files are skipped.
    assert _get_text_extractor(".hidden.txt") is None


def test_extract_txt_missing_file_returns_placeholder():
    out = _extract_text_from_txt("/no/such/file.txt")
    assert out.startswith("[Error extracting text from")


def test_extract_txt_reads_content(tmp_path):
    p = tmp_path / "a.txt"
    _write(str(p), "line1\nline2")
    assert _extract_text_from_txt(str(p)) == "line1\nline2"


def test_extract_json_valid_and_invalid(tmp_path):
    good = tmp_path / "good.json"
    _write(str(good), json.dumps({"x": 1}))
    assert '"x": 1' in extract_text_from_json(str(good))

    bad = tmp_path / "bad.json"
    _write(str(bad), "{not valid json")
    assert extract_text_from_json(str(bad)).startswith("[Error extracting text from")


def test_extract_csv_and_markdown(tmp_path):
    csv_path = tmp_path / "d.csv"
    _write(str(csv_path), "a,b\n1,2\n")
    assert "a,b" in extract_text_from_csv(str(csv_path))

    md_path = tmp_path / "d.md"
    _write(str(md_path), "# Title\n\ntext")
    assert "# Title" in extract_text_from_markdown(str(md_path))


def test_extract_xml_valid_and_invalid(tmp_path):
    good = tmp_path / "g.xml"
    _write(str(good), "<root><a>hello</a><b>world</b></root>")
    text = extract_text_from_xml(str(good))
    assert "hello" in text and "world" in text

    bad = tmp_path / "b.xml"
    _write(str(bad), "<root><unclosed>")
    assert extract_text_from_xml(str(bad)).startswith("[Error extracting text from")


def test_extract_pdf_bad_file_returns_placeholder(tmp_path):
    fake = tmp_path / "fake.pdf"
    _write(str(fake), "not really a pdf")
    assert extract_text_from_pdf(str(fake)).startswith("[Error extracting text from")


# ---------------------------------------------------------------------------
# semantic compression: bounds and bad input
# ---------------------------------------------------------------------------
def test_semantic_compress_empty_and_none():
    assert semantic_compress_text("") == ""
    assert semantic_compress_text(None) is None


def test_semantic_compress_full_level_returns_input():
    text = "One. Two. Three. Four."
    assert semantic_compress_text(text, compression_level=1.0) == text


def test_semantic_compress_short_text_unchanged():
    text = "Only one sentence here."
    assert semantic_compress_text(text, compression_level=0.1) == text


def test_semantic_compress_reduces_long_text():
    sentences = " ".join(
        f"Sentence number {i} contains distinctive words like alpha{i}."
        for i in range(10)
    )
    compressed = semantic_compress_text(sentences, compression_level=0.3)
    assert "[Compressed]" in compressed
    assert len(compressed) < len(sentences)


def test_semantic_compress_out_of_range_level_is_clamped():
    text = "One. Two. Three. Four. Five. Six."
    # Negative level should be clamped to 0.0 (keeps a minimum of 2 sentences).
    result = semantic_compress_text(text, compression_level=-5.0)
    assert isinstance(result, str)
    assert result  # non-empty


# ---------------------------------------------------------------------------
# write_document_context
# ---------------------------------------------------------------------------
def test_write_document_context_creates_missing_parent_dir(tmp_path):
    out = tmp_path / "nested" / "deep" / "context.md"
    context = {
        "output_file": str(out),
        "summary": "## Summary\n- **Total Files**: 1\n",
        "total_tokens": 3,
        "document_groups": {
            "Root": [
                {
                    "filename": "a.txt",
                    "relative_path": "a.txt",
                    "extension": ".txt",
                    "sanitized_content": "hello",
                    "tokens": 3,
                    "compression_applied": False,
                }
            ]
        },
    }
    write_document_context(context)
    assert out.exists()
    written = out.read_text()
    assert "a.txt" in written
    assert "hello" in written


def test_write_document_context_default_filename(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write_document_context({"summary": "s", "document_groups": {}})
    assert (tmp_path / "document_context.md").exists()


# ---------------------------------------------------------------------------
# tree helper (kept from original suite)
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
