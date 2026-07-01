import json
import os

import pytest

from docsingest import ingest
from docsingest.ingest import (
    _get_text_extractor,
    extract_text_from_csv,
    extract_text_from_docx,
    extract_text_from_json,
    extract_text_from_markdown,
    extract_text_from_pdf,
    extract_text_from_pptx,
    extract_text_from_xls,
    extract_text_from_xlsx,
    extract_text_from_xml,
    ingest_documents,
    load_ignore_patterns,
    semantic_compress_text,
    write_document_context,
    _extract_text_from_txt,
)
from docsingest.tree_generator import _is_skipped_file


@pytest.fixture
def sample_dir(tmp_path):
    """A directory with a couple of ingestible documents."""
    (tmp_path / "notes.txt").write_text("Hello world. This is a test document.")
    (tmp_path / "data.csv").write_text("name,age\nAlice,30\nBob,25")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "readme.md").write_text("# Title\n\nSome markdown content.")
    return tmp_path


def test_ingest_directory(sample_dir, tmp_path):
    output_file = str(tmp_path / "out.md")

    summary, tree, content, pii_reports = ingest(
        input_directory=str(sample_dir),
        agent_prompt="Test Compliance Officer",
        output_file=output_file,
        pii_analysis=False,
    )

    assert "- **Total Files Processed**:" in summary
    assert "- **Total Tokens**:" in summary
    assert len(tree.split("\n")) > 0
    assert os.path.exists(output_file)
    # Three documents across two directories were ingested.
    total = sum(len(docs) for docs in content.values())
    assert total == 3


def test_empty_directory(tmp_path):
    summary, tree, content, _ = ingest(
        input_directory=str(tmp_path), pii_analysis=False
    )
    assert "- **Total Files Processed**: 0" in summary
    assert content == {}


def test_ingest_missing_directory_raises(tmp_path):
    missing = str(tmp_path / "does_not_exist")
    with pytest.raises(FileNotFoundError):
        ingest(input_directory=missing, pii_analysis=False)


def test_ingest_path_is_file_raises(tmp_path):
    a_file = tmp_path / "a_file.txt"
    a_file.write_text("content")
    with pytest.raises(NotADirectoryError):
        ingest(input_directory=str(a_file), pii_analysis=False)


def test_ingest_documents_missing_directory_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        ingest_documents(str(tmp_path / "nope"))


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
# Text extractors
# ---------------------------------------------------------------------------


def test_extract_txt(tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("plain text content")
    assert _extract_text_from_txt(str(f)) == "plain text content"


def test_extract_txt_missing_file_returns_error_marker(tmp_path):
    result = _extract_text_from_txt(str(tmp_path / "missing.txt"))
    assert result.startswith("[Error extracting text from")


def test_extract_markdown(tmp_path):
    f = tmp_path / "f.md"
    f.write_text("# Header\n\ntext")
    assert "# Header" in extract_text_from_markdown(str(f))


def test_extract_csv(tmp_path):
    f = tmp_path / "f.csv"
    f.write_text("a,b\n1,2")
    out = extract_text_from_csv(str(f))
    assert "a,b" in out
    assert "1,2" in out


def test_extract_json(tmp_path):
    f = tmp_path / "f.json"
    f.write_text(json.dumps({"key": "value"}))
    out = extract_text_from_json(str(f))
    assert "key" in out
    assert "value" in out


def test_extract_json_invalid_returns_error_marker(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("{not valid json")
    out = extract_text_from_json(str(f))
    assert out.startswith("[Error extracting text from")


def test_extract_xml(tmp_path):
    f = tmp_path / "f.xml"
    f.write_text("<root><child>hello</child></root>")
    out = extract_text_from_xml(str(f))
    assert "hello" in out


def test_extract_xml_malformed_returns_error_marker(tmp_path):
    f = tmp_path / "bad.xml"
    f.write_text("<root><child>hello</root>")
    out = extract_text_from_xml(str(f))
    assert out.startswith("[Error extracting text from")


@pytest.mark.parametrize(
    "extractor",
    [
        extract_text_from_docx,
        extract_text_from_xlsx,
        extract_text_from_xls,
        extract_text_from_pdf,
        extract_text_from_pptx,
    ],
)
def test_binary_extractors_on_bad_input_return_error_marker(extractor, tmp_path):
    """Binary-format extractors must not crash on garbage/invalid files."""
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"this is not a real office/pdf document")
    result = extractor(str(bad))
    assert result.startswith("[Error extracting text from")


@pytest.mark.parametrize(
    "extractor",
    [
        extract_text_from_docx,
        extract_text_from_xlsx,
        extract_text_from_pdf,
        extract_text_from_pptx,
    ],
)
def test_binary_extractors_on_missing_file_return_error_marker(extractor, tmp_path):
    result = extractor(str(tmp_path / "missing.bin"))
    assert result.startswith("[Error extracting text from")


def test_get_text_extractor_known_and_unknown():
    assert _get_text_extractor("file.txt") is not None
    assert _get_text_extractor("file.csv") is not None
    assert _get_text_extractor("file.unknownext") is None
    # Hidden files are skipped
    assert _get_text_extractor(".hidden.txt") is None


def test_get_text_extractor_is_case_insensitive():
    assert _get_text_extractor("REPORT.TXT") is not None
    assert _get_text_extractor("Data.CSV") is not None


# ---------------------------------------------------------------------------
# Ignore patterns
# ---------------------------------------------------------------------------


def test_load_ignore_patterns_missing_file(tmp_path):
    assert load_ignore_patterns(str(tmp_path)) == []


def test_load_ignore_patterns_skips_comments_and_blanks(tmp_path):
    (tmp_path / ".docsingest_ignore").write_text(
        "*.log\n" "   # indented comment\n" "# normal comment\n" "\n" "   \n" "*.tmp\n"
    )
    patterns = load_ignore_patterns(str(tmp_path))
    assert patterns == ["*.log", "*.tmp"]


def test_ingest_respects_ignore_patterns(tmp_path):
    (tmp_path / "keep.txt").write_text("keep me")
    (tmp_path / "skip.log").write_text("skip me")
    (tmp_path / ".docsingest_ignore").write_text("*.log\n")

    result = ingest_documents(str(tmp_path))
    files = [
        doc["filename"] for docs in result["document_groups"].values() for doc in docs
    ]
    assert "keep.txt" in files
    assert "skip.log" not in files


# ---------------------------------------------------------------------------
# Semantic compression
# ---------------------------------------------------------------------------


def test_semantic_compress_empty_text():
    assert semantic_compress_text("") == ""


def test_semantic_compress_level_one_returns_original():
    text = "One. Two. Three. Four. Five."
    assert semantic_compress_text(text, compression_level=1.0) == text


def test_semantic_compress_short_text_unchanged():
    text = "Only one sentence here."
    assert semantic_compress_text(text, compression_level=0.5) == text


def test_semantic_compress_reduces_long_text():
    sentences = " ".join(
        f"Sentence number {i} discusses a distinct and unique topic area."
        for i in range(20)
    )
    compressed = semantic_compress_text(sentences, compression_level=0.3)
    assert "[Compressed]" in compressed
    assert len(compressed) < len(sentences)


def test_semantic_compress_clamps_out_of_range_level():
    text = "Alpha beta. Gamma delta. Epsilon zeta. Eta theta."
    # Negative clamps to 0.0 -> keeps at least 2 sentences, no crash
    assert isinstance(semantic_compress_text(text, compression_level=-5.0), str)
    # Above 1.0 clamps to 1.0 -> returns original
    assert semantic_compress_text(text, compression_level=5.0) == text


# ---------------------------------------------------------------------------
# write_document_context
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Compliance pipeline (ingest orchestration)
# ---------------------------------------------------------------------------


SENSITIVE_TEXT = (
    "CUI//SP-PRVCY\n"
    "This document contains export controlled technical data subject to ITAR.\n"
    "Employee SSN: 123-45-6789 and email jane.doe@example.com.\n"
    "ECCN 3A001 applies. Night vision and guidance systems described herein.\n"
)


def test_ingest_full_compliance_pipeline(tmp_path):
    doc_dir = tmp_path / "docs"
    doc_dir.mkdir()
    (doc_dir / "sensitive.txt").write_text(SENSITIVE_TEXT)

    output = str(tmp_path / "out.md")
    audit = str(tmp_path / "audit.jsonl")
    report = str(tmp_path / "compliance.md")

    summary, tree, content, pii_reports = ingest(
        input_directory=str(doc_dir),
        output_file=output,
        pii_analysis=True,
        cui_scan=True,
        sanitize=True,
        export_control=True,
        enhanced_pii=True,
        audit_log_path=audit,
        compliance_report_path=report,
    )

    assert "Defense Compliance Summary" in summary
    assert os.path.exists(output)
    assert os.path.exists(audit)
    assert os.path.exists(report)

    report_text = open(report, encoding="utf-8").read()
    assert "Defense Compliance Report" in report_text


def test_ingest_compliance_no_findings_still_succeeds(tmp_path):
    doc_dir = tmp_path / "docs"
    doc_dir.mkdir()
    (doc_dir / "boring.txt").write_text("The weather is nice today. Birds are singing.")

    output = str(tmp_path / "out.md")
    summary, _, _, _ = ingest(
        input_directory=str(doc_dir),
        output_file=output,
        pii_analysis=False,
        cui_scan=True,
        export_control=True,
    )
    assert isinstance(summary, str)
    assert os.path.exists(output)


def test_write_document_context(tmp_path):
    out = tmp_path / "report.md"
    context = {
        "output_file": str(out),
        "summary": "## Summary line",
        "total_tokens": 42,
        "document_groups": {
            "Root": [
                {
                    "filename": "a.txt",
                    "relative_path": "a.txt",
                    "extension": ".txt",
                    "sanitized_content": "hello\x00world",
                    "tokens": 2,
                    "compression_applied": False,
                }
            ]
        },
    }
    write_document_context(context)
    written = out.read_text()
    assert "# Document Ingestion Report" in written
    assert "a.txt" in written
    # Null bytes are stripped from content.
    assert "\x00" not in written
    assert "helloworld" in written
