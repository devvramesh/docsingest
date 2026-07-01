"""Bad / missing input tests for the DocumentSanitizer."""

import pytest

from docsingest.compliance.sanitizer import DocumentSanitizer


@pytest.fixture
def sanitizer():
    return DocumentSanitizer()


def test_analyze_missing_file_raises(sanitizer):
    with pytest.raises(FileNotFoundError):
        sanitizer.analyze("/no/such/file.docx")


def test_analyze_text_empty_is_clean(sanitizer):
    report = sanitizer.analyze_text("", filename="empty.txt")
    assert report.risk_score == 0
    assert report.findings == []


def test_analyze_text_plain_is_clean(sanitizer):
    report = sanitizer.analyze_text(
        "Just a perfectly ordinary sentence.", filename="plain.txt"
    )
    assert report.macros_detected is False
    assert report.hidden_content_detected is False


def test_analyze_unknown_extension_does_not_crash(sanitizer, tmp_path):
    f = tmp_path / "data.unknown"
    f.write_text("some content with http://example.com")
    report = sanitizer.analyze(str(f))
    # Unknown types still get hyperlink analysis and a SHA-256.
    assert report.sha256_before
    assert report.file_type == ".unknown"
