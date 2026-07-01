import json
import os

import pytest

from docsingest import ingest
from docsingest.ingest import (
    _extract_text_from_txt,
    _get_text_extractor,
    extract_text_from_csv,
    extract_text_from_docx,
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


@pytest.fixture
def sample_tree(tmp_path):
    """Create a small directory tree with a couple of ingestible files."""
    (tmp_path / "notes.txt").write_text("Hello world. This is a note.", encoding="utf-8")
    (tmp_path / "data.csv").write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "readme.md").write_text("# Title\n\nSome markdown body.", encoding="utf-8")
    return tmp_path


def test_ingest_directory(sample_tree, tmp_path):
    output_file = str(tmp_path / "out.md")

    summary, tree, content, pii_reports = ingest(
        input_directory=str(sample_tree),
        agent_prompt="Test Compliance Officer",
        output_file=output_file,
        pii_analysis=False,
    )

    assert "- **Total Files Processed**:" in summary
    assert "- **Total Tokens**:" in summary
    assert len(tree.split("\n")) > 0
    assert os.path.exists(output_file)
    # Three ingestible files across two directories.
    total = sum(len(docs) for docs in content.values())
    assert total == 3
    assert isinstance(pii_reports, dict)


def test_empty_directory(tmp_path):
    summary, tree, content, _ = ingest(
        input_directory=str(tmp_path),
        pii_analysis=False,
        output_file=str(tmp_path / "empty.md"),
    )
    assert "- **Total Files Processed**: 0" in summary


def test_ingest_nonexistent_directory_returns_zero(tmp_path):
    """os.walk over a missing directory yields nothing rather than crashing."""
    missing = str(tmp_path / "does_not_exist")
    summary, _, content, _ = ingest(
        input_directory=missing,
        pii_analysis=False,
        output_file=str(tmp_path / "missing.md"),
    )
    assert "- **Total Files Processed**: 0" in summary
    assert content == {}


def test_ingest_output_to_missing_dir_raises(sample_tree, tmp_path):
    """Writing the report to a non-existent directory surfaces the error."""
    bad_output = str(tmp_path / "no_such_dir" / "out.md")
    with pytest.raises(FileNotFoundError):
        ingest(
            input_directory=str(sample_tree),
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
        assert not _is_skipped_file(file_path), f"Incorrectly skipped {file_path}"


# --- Text extractors: happy path + bad/missing input ---


def test_extract_txt_and_md(tmp_path):
    txt = tmp_path / "a.txt"
    txt.write_text("plain text", encoding="utf-8")
    assert _extract_text_from_txt(str(txt)) == "plain text"

    md = tmp_path / "a.md"
    md.write_text("# heading", encoding="utf-8")
    assert "# heading" in extract_text_from_markdown(str(md))


def test_extract_txt_missing_file_returns_error_marker():
    result = _extract_text_from_txt("/no/such/file.txt")
    assert result.startswith("[Error extracting text")


def test_extract_markdown_missing_file_returns_error_marker():
    result = extract_text_from_markdown("/no/such/file.md")
    assert result.startswith("[Error extracting text")


def test_extract_csv(tmp_path):
    csv_file = tmp_path / "data.csv"
    csv_file.write_text("name,age\nAlice,30\n", encoding="utf-8")
    out = extract_text_from_csv(str(csv_file))
    assert "name,age" in out
    assert "Alice,30" in out


def test_extract_json(tmp_path):
    json_file = tmp_path / "data.json"
    json_file.write_text(json.dumps({"k": "v"}), encoding="utf-8")
    out = extract_text_from_json(str(json_file))
    assert '"k": "v"' in out


def test_extract_json_invalid_returns_error_marker(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not valid json", encoding="utf-8")
    assert extract_text_from_json(str(bad)).startswith("[Error extracting text")


def test_extract_xml(tmp_path):
    xml_file = tmp_path / "doc.xml"
    xml_file.write_text("<root><a>hello</a><b>world</b></root>", encoding="utf-8")
    out = extract_text_from_xml(str(xml_file))
    assert "hello" in out
    assert "world" in out


def test_extract_xml_malformed_returns_error_marker(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("<root><unclosed>", encoding="utf-8")
    assert extract_text_from_xml(str(bad)).startswith("[Error extracting text")


def test_extract_docx_missing_file_returns_error_marker():
    assert extract_text_from_docx("/no/such/file.docx").startswith(
        "[Error extracting text"
    )


def test_extract_pdf_handles_none_page_text(tmp_path, monkeypatch):
    """A page whose extract_text() returns None must not abort extraction."""
    import PyPDF2

    class _FakePage:
        def extract_text(self):
            return None

    class _FakeReader:
        def __init__(self, *_args, **_kwargs):
            self.pages = [_FakePage()]

    pdf = tmp_path / "empty.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    monkeypatch.setattr(PyPDF2, "PdfReader", _FakeReader)

    result = extract_text_from_pdf(str(pdf))
    # No error marker, just an empty page separated by newline.
    assert not result.startswith("[Error extracting text")
    assert result == "\n"


# --- _get_text_extractor ---


@pytest.mark.parametrize(
    "filename",
    ["a.txt", "b.md", "c.csv", "d.json", "e.xml", "f.docx", "g.pdf", "h.xlsx"],
)
def test_get_text_extractor_known_extensions(filename):
    assert _get_text_extractor(filename) is not None


def test_get_text_extractor_unknown_extension():
    assert _get_text_extractor("archive.zip") is None


def test_get_text_extractor_skips_hidden_files():
    assert _get_text_extractor(".hidden.txt") is None


def test_get_text_extractor_is_case_insensitive():
    assert _get_text_extractor("REPORT.TXT") is not None


# --- semantic_compress_text ---


def test_semantic_compress_empty_text():
    assert semantic_compress_text("") == ""


def test_semantic_compress_full_level_returns_input():
    text = "One. Two. Three. Four."
    assert semantic_compress_text(text, compression_level=1.0) == text


def test_semantic_compress_short_text_unchanged():
    text = "Only one sentence here."
    assert semantic_compress_text(text, compression_level=0.5) == text


def test_semantic_compress_clamps_out_of_range_level():
    # Negative level is clamped to 0.0 and should not raise.
    text = "Alpha beta. Gamma delta. Epsilon zeta. Eta theta."
    result = semantic_compress_text(text, compression_level=-5.0)
    assert isinstance(result, str)


def test_semantic_compress_reduces_long_text():
    sentences = [f"Sentence number {i} has some unique words {i}." for i in range(10)]
    text = " ".join(sentences)
    compressed = semantic_compress_text(text, compression_level=0.3)
    assert "[Compressed]" in compressed
    assert len(compressed) < len(text)


# --- load_ignore_patterns ---


def test_load_ignore_patterns_missing_file(tmp_path):
    assert load_ignore_patterns(str(tmp_path)) == []


def test_load_ignore_patterns_reads_patterns(tmp_path):
    (tmp_path / ".docsingest_ignore").write_text(
        "*.log\nbuild/\n\n# a comment\n", encoding="utf-8"
    )
    patterns = load_ignore_patterns(str(tmp_path))
    assert "*.log" in patterns
    assert "build/" in patterns
    assert "# a comment" not in patterns


def test_load_ignore_patterns_ignores_indented_comments(tmp_path):
    """Comments with leading whitespace must still be treated as comments."""
    (tmp_path / ".docsingest_ignore").write_text(
        "   # indented comment\n\t# tabbed comment\n*.tmp\n", encoding="utf-8"
    )
    patterns = load_ignore_patterns(str(tmp_path))
    assert patterns == ["*.tmp"]


def test_ignore_patterns_applied_during_ingest(tmp_path):
    (tmp_path / "keep.txt").write_text("keep me", encoding="utf-8")
    (tmp_path / "skip.log").write_text("drop me", encoding="utf-8")
    (tmp_path / ".docsingest_ignore").write_text("*.log\n", encoding="utf-8")

    context = ingest_documents(str(tmp_path))
    names = [
        doc["filename"]
        for docs in context["document_groups"].values()
        for doc in docs
    ]
    assert "keep.txt" in names
    assert "skip.log" not in names


# --- ingest_documents / write_document_context ---


def test_ingest_documents_with_compression(sample_tree):
    context = ingest_documents(str(sample_tree), compress_content=True)
    assert context["summary"]
    for docs in context["document_groups"].values():
        for doc in docs:
            assert doc["compression_applied"] is True


def test_write_document_context_creates_file(tmp_path):
    output = tmp_path / "report.md"
    context = {
        "output_file": str(output),
        "summary": "## Summary\n- **Total Files**: 1\n",
        "total_tokens": 5,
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
    written = output.read_text(encoding="utf-8")
    assert "# Document Ingestion Report" in written
    assert "a.txt" in written
    # Null bytes stripped from content.
    assert "\x00" not in written
