"""Tests for the docsingest command-line interface (docsingest.cli).

The CLI was previously almost entirely uncovered. These tests exercise
argument handling, success/error exit codes, PII report printing, and the
handling of bad / missing input directories.
"""

import os

import pytest

from docsingest.cli import main, _print_pii_report


@pytest.fixture
def sample_dir(tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "a.txt").write_text("The quick brown fox jumps over the lazy dog.")
    (d / "b.md").write_text("# Heading\n\nBody text.")
    return d


def test_main_basic_success(sample_dir, tmp_path):
    out = tmp_path / "out.md"
    rc = main([str(sample_dir), "-o", str(out), "--no-pii-analysis"])
    assert rc == 0
    assert os.path.exists(out)


def test_main_missing_directory_returns_error(tmp_path, capsys):
    out = tmp_path / "out.md"
    rc = main([str(tmp_path / "nope"), "-o", str(out), "--no-pii-analysis"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "Error during document analysis" in err
    assert not os.path.exists(out)


def test_main_file_instead_of_directory_returns_error(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hi")
    rc = main([str(f), "-o", str(tmp_path / "out.md"), "--no-pii-analysis"])
    assert rc == 1


def test_main_with_compression(sample_dir, tmp_path):
    out = tmp_path / "out.md"
    rc = main(
        [
            str(sample_dir),
            "-o",
            str(out),
            "--no-pii-analysis",
            "--compress",
            "--compression-level",
            "0.4",
        ]
    )
    assert rc == 0


def test_main_verbose(sample_dir, tmp_path):
    out = tmp_path / "out.md"
    rc = main([str(sample_dir), "-o", str(out), "--no-pii-analysis", "-v"])
    assert rc == 0


def test_main_with_pii_analysis_and_report(tmp_path, capsys):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "pii.txt").write_text(
        "Contact John Doe at john.doe@example.com, SSN 123-45-6789."
    )
    out = tmp_path / "out.md"
    rc = main([str(d), "-o", str(out)])
    assert rc == 0
    stdout = capsys.readouterr().out
    assert "Detailed PII Analysis" in stdout


def test_main_defense_mode(sample_dir, tmp_path):
    out = tmp_path / "out.md"
    report = tmp_path / "compliance.md"
    audit = tmp_path / "audit.jsonl"
    rc = main(
        [
            str(sample_dir),
            "-o",
            str(out),
            "--no-pii-analysis",
            "--defense-mode",
            "--compliance-report",
            str(report),
            "--audit-log",
            str(audit),
        ]
    )
    assert rc == 0
    assert os.path.exists(out)
    # Audit log should have been created and populated.
    assert os.path.exists(audit)


def test_main_individual_compliance_flags(sample_dir, tmp_path):
    out = tmp_path / "out.md"
    rc = main(
        [
            str(sample_dir),
            "-o",
            str(out),
            "--no-pii-analysis",
            "--cui-scan",
            "--export-control",
            "--sanitize",
        ]
    )
    assert rc == 0


def test_main_requires_directory_argument():
    # argparse should exit (SystemExit) when the positional arg is missing.
    with pytest.raises(SystemExit):
        main([])


def test_print_pii_report(capsys):
    report = {
        "pii_detected": True,
        "risk_score": 60,
        "pii_details": {"ssn": ["123-45-6789"], "emails": ["a@b.com"]},
        "recommended_actions": ["Perform PII redaction"],
    }
    _print_pii_report("secret.txt", report)
    out = capsys.readouterr().out
    assert "secret.txt" in out
    assert "PII Detected: Yes" in out
    assert "Risk Score: 60" in out
    assert "Perform PII redaction" in out


def test_print_pii_report_no_pii(capsys):
    report = {"pii_detected": False, "risk_score": 0}
    _print_pii_report("clean.txt", report)
    out = capsys.readouterr().out
    assert "PII Detected: No" in out
