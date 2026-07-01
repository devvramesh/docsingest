import json
import os

import pytest

from docsingest import ingest
from docsingest.ingest import (
    DEFAULT_COMPLIANCE_PROMPT,
    _get_text_extractor,
    extract_text_from_csv,
    extract_text_from_json,
    extract_text_from_markdown,
    extract_text_from_xml,
    ingest_documents,
    load_ignore_patterns,
    semantic_compress_text,
    write_document_context,
)
from docsingest.tree_generator import _is_skipped_file

# fmt: off


@pytest.fixture
def sample_tree(tmp_path):
    """Create a small directory tree with a couple of ingestible files."""
    (tmp_path / "notes.txt").write_text("Hello world. This is a note.")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "data.csv").write_text("a,b\n1,2\n")
    (sub / "info.md").write_text("# Title\n\nSome markdown body.")
    return tmp_path


def test_ingest_directory(sample_tree, tmp_path):
    output_file = str(tmp_path / "test_output.md")

    summary, tree, content, pii_reports = ingest(
        input_directory=str(sample_tree),
        agent_prompt="Test Compliance Officer",
        output_file=output_file,
        pii_analysis=False,
    )

    # Validate summary
    assert "- **Total Files Processed**:" in summary
    assert "- **Total Tokens**:" in summary

    # Validate tree
    assert len(tree.split("\n")) > 0

    # Content grouped by directory, three files ingested
    total = sum(len(docs) for docs in content.values())
    assert total == 3

    # Validate output file was written
    assert os.path.exists(output_file)


def test_empty_directory(tmp_path):
    test_dir = tmp_path / "empty_test_dir"
    test_dir.mkdir()

    summary, tree, content, pii_reports = ingest(
        input_directory=str(test_dir),
        output_file=str(tmp_path / "out.md"),
        pii_analysis=False,
    )

    assert "- **Total Files Processed**: 0" in summary
    assert content == {}
    assert pii_reports == {}


def test_ingest_with_pii_analysis(tmp_path):
    doc = tmp_path / "contact.txt"
    doc.write_text("Email john.doe@example.com and SSN 123-45-6789.")

    summary, tree, content, pii_reports = ingest(
        input_directory=str(tmp_path),
        output_file=str(tmp_path / "out.md"),
        pii_analysis=True,
    )

    assert "contact.txt" in pii_reports
    assert pii_reports["contact.txt"]["pii_detected"] is True


def test_ingest_default_prompt_used(tmp_path):
    (tmp_path / "a.txt").write_text("plain text")
    # agent_prompt None falls back to the default prompt.
    summary, _, _, _ = ingest(
        input_directory=str(tmp_path),
        agent_prompt=None,
        output_file=str(tmp_path / "out.md"),
        pii_analysis=False,
    )
    assert DEFAULT_COMPLIANCE_PROMPT.strip().split("\n")[0]  # sanity
    assert "Document Ingestion Summary" in summary


def test_ingest_propagates_errors(tmp_path):
    # Force an error by using an output path in a missing directory.
    bad_output = str(tmp_path / "missing_dir" / "out.md")
    (tmp_path / "a.txt").write_text("data")
    with pytest.raises(FileNotFoundError):
        ingest(
            input_directory=str(tmp_path),
            output_file=bad_output,
            pii_analysis=False,
        )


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


# --- ingest_documents core ---


def test_ingest_documents_groups_and_tokens(sample_tree):
    result = ingest_documents(str(sample_tree))
    assert result["total_tokens"] > 0
    total = sum(len(docs) for docs in result["document_groups"].values())
    assert total == 3
    # Root-level file grouped under 'Root'
    assert "Root" in result["document_groups"]


def test_ingest_documents_skips_unknown_extensions(tmp_path):
    (tmp_path / "keep.txt").write_text("keep me")
    (tmp_path / "skip.bin").write_text("binary-ish")
    (tmp_path / ".hidden.txt").write_text("hidden")

    result = ingest_documents(str(tmp_path))
    names = []
    for docs in result["document_groups"].values():
        for doc in docs:
            names.append(doc["filename"])
    assert "keep.txt" in names
    assert "skip.bin" not in names
    assert ".hidden.txt" not in names


def test_ingest_documents_with_compression(tmp_path):
    sentences = [
        f"Sentence number {i} carries some unique payload words."
        for i in range(20)
    ]
    long_text = " ".join(sentences)
    (tmp_path / "long.txt").write_text(long_text)

    result = ingest_documents(
        str(tmp_path), compress_content=True, compression_level=0.3
    )
    doc = result["document_groups"]["Root"][0]
    assert doc["compression_applied"] is True
    assert "[Compressed]" in doc["sanitized_content"]


# --- load_ignore_patterns ---


def test_load_ignore_patterns_missing_file(tmp_path):
    assert load_ignore_patterns(str(tmp_path)) == []


def test_load_ignore_patterns_reads_and_filters_comments(tmp_path):
    (tmp_path / ".docsingest_ignore").write_text(
        "# comment line\n*.log\n\n  secret.txt  \n"
    )
    patterns = load_ignore_patterns(str(tmp_path))
    assert "*.log" in patterns
    assert "secret.txt" in patterns
    assert not any(p.startswith("#") for p in patterns)


def test_ingest_documents_honors_ignore_patterns(tmp_path):
    (tmp_path / ".docsingest_ignore").write_text("*.log\nignored_dir\n")
    (tmp_path / "keep.txt").write_text("keep")
    (tmp_path / "drop.log").write_text("drop")
    ignored_dir = tmp_path / "ignored_dir"
    ignored_dir.mkdir()
    (ignored_dir / "inside.txt").write_text("should not appear")

    result = ingest_documents(str(tmp_path))
    names = []
    for docs in result["document_groups"].values():
        for doc in docs:
            names.append(doc["filename"])
    assert "drop.log" not in names
    assert "inside.txt" not in names


# --- semantic_compress_text ---


def test_semantic_compress_empty_and_full_level():
    assert semantic_compress_text("", 0.5) == ""
    text = "One. Two. Three."
    assert semantic_compress_text(text, 1.0) == text


def test_semantic_compress_short_text_returned_verbatim():
    text = "Only one sentence here."
    assert semantic_compress_text(text, 0.5) == text


def test_semantic_compress_reduces_long_text():
    sentences = [
        (
            f"Distinct sentence {i} about topic {i} with many meaningful "
            "words here."
        )
        for i in range(10)
    ]
    text = " ".join(sentences)
    compressed = semantic_compress_text(text, 0.3)
    assert "[Compressed]" in compressed
    assert len(compressed) < len(text)


def test_semantic_compress_clamps_out_of_range_level():
    text = "Alpha beta. Gamma delta. Epsilon zeta."
    # Negative level is clamped to 0.0 which keeps a minimum of 2 sentences.
    result = semantic_compress_text(text, -5.0)
    assert isinstance(result, str)
    assert result  # non-empty


# --- extractors ---


def test_extract_text_from_json(tmp_path):
    p = tmp_path / "d.json"
    p.write_text(json.dumps({"key": "value", "n": 1}))
    out = extract_text_from_json(str(p))
    assert "key" in out and "value" in out


def test_extract_text_from_csv(tmp_path):
    p = tmp_path / "d.csv"
    p.write_text("name,age\nAlice,30\n")
    out = extract_text_from_csv(str(p))
    assert "Alice" in out and "name" in out


def test_extract_text_from_xml(tmp_path):
    p = tmp_path / "d.xml"
    p.write_text("<root><child>hello</child><child>world</child></root>")
    out = extract_text_from_xml(str(p))
    assert "hello" in out and "world" in out


def test_extract_text_from_markdown(tmp_path):
    p = tmp_path / "d.md"
    p.write_text("# Heading\n\nbody text")
    out = extract_text_from_markdown(str(p))
    assert "Heading" in out and "body text" in out


def test_extractor_returns_error_string_on_bad_file(tmp_path):
    p = tmp_path / "broken.json"
    p.write_text("{not valid json")
    out = extract_text_from_json(str(p))
    assert out.startswith("[Error extracting text")


def test_get_text_extractor_mapping():
    assert _get_text_extractor("a.txt") is not None
    assert _get_text_extractor("a.PDF") is not None  # case-insensitive
    assert _get_text_extractor("a.unknown") is None
    assert _get_text_extractor(".hidden.txt") is None


# --- write_document_context ---


def test_write_document_context_writes_report(tmp_path):
    output_path = tmp_path / "report.md"
    context = {
        "output_file": str(output_path),
        "summary": (
            "\n## Document Ingestion Summary\n"
            "- **Total Files Processed**: 1\n"
        ),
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
    write_document_context(context)
    written = output_path.read_text()
    assert "# Document Ingestion Report" in written
    assert "a.txt" in written
    # Null byte stripped
    assert "\x00" not in written
    assert "hello world" in written


def test_write_document_context_raises_on_bad_path(tmp_path):
    context = {
        "output_file": str(tmp_path / "nope" / "report.md"),
        "summary": "s",
        "document_groups": {},
    }
    with pytest.raises(FileNotFoundError):
        write_document_context(context)

# fmt: on
