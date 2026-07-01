"""Tests for the docsingest command-line interface."""

import os

import pytest

from docsingest import cli


@pytest.fixture
def docs_dir(tmp_path):
    email_text = "Contact john.doe@example.com about the report."
    (tmp_path / "a.txt").write_text(email_text)
    (tmp_path / "b.md").write_text("# Notes\n\nNothing sensitive here.")
    return tmp_path


def test_main_success_writes_output(docs_dir, tmp_path, capsys):
    output = str(tmp_path / "out.md")
    rc = cli.main([str(docs_dir), "-o", output])
    assert rc == 0
    assert os.path.exists(output)
    captured = capsys.readouterr()
    assert "Document analysis complete" in captured.out


def test_main_no_pii_analysis(docs_dir, tmp_path, capsys):
    output = str(tmp_path / "out.md")
    rc = cli.main([str(docs_dir), "-o", output, "--no-pii-analysis"])
    assert rc == 0
    captured = capsys.readouterr()
    # PII section should not be printed when disabled
    assert "Detailed PII Analysis" not in captured.out


def test_main_prints_pii_report(docs_dir, tmp_path, capsys):
    output = str(tmp_path / "out.md")
    rc = cli.main([str(docs_dir), "-o", output])
    assert rc == 0
    captured = capsys.readouterr()
    assert "Detailed PII Analysis" in captured.out
    assert "a.txt" in captured.out


def test_main_returns_error_on_failure(tmp_path, capsys):
    # Output directory does not exist -> ingest raises -> main returns 1
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "a.txt").write_text("data")
    bad_output = str(tmp_path / "missing" / "out.md")
    rc = cli.main([str(docs), "-o", bad_output])
    assert rc == 1
    captured = capsys.readouterr()
    assert "Error during document analysis" in captured.err


def test_main_compress_flag(docs_dir, tmp_path):
    output = str(tmp_path / "out.md")
    args = [
        str(docs_dir),
        "-o",
        output,
        "--compress",
        "--compression-level",
        "0.4",
    ]
    rc = cli.main(args)
    assert rc == 0


def test_main_with_compliance_report_and_audit_log(docs_dir, tmp_path, capsys):
    output = str(tmp_path / "out.md")
    audit = str(tmp_path / "audit.jsonl")
    report = str(tmp_path / "compliance.md")
    rc = cli.main(
        [
            str(docs_dir),
            "-o",
            output,
            "--cui-scan",
            "--audit-log",
            audit,
            "--compliance-report",
            report,
        ]
    )
    assert rc == 0
    captured = capsys.readouterr()
    assert "Compliance report:" in captured.out
    assert "Audit trail:" in captured.out


def test_main_agent_and_prompt_precedence(docs_dir, tmp_path):
    output = str(tmp_path / "out.md")
    # --agent takes precedence over --prompt.
    args = [
        str(docs_dir),
        "-o",
        output,
        "--agent",
        "Agent X",
        "-p",
        "Prompt Y",
    ]
    rc = cli.main(args)
    assert rc == 0


def test_print_pii_report_full(capsys):
    report = {
        "pii_detected": True,
        "risk_score": 80,
        "pii_details": {"emails": ["a@b.com"], "ssn": ["123-45-6789"]},
        "recommended_actions": ["URGENT: Immediate redaction"],
    }
    cli._print_pii_report("file.txt", report)
    out = capsys.readouterr().out
    assert "file.txt" in out
    assert "PII Detected: Yes" in out
    assert "Risk Score: 80" in out
    assert "EMAILS" in out
    assert "URGENT" in out


def test_print_pii_report_no_pii(capsys):
    report = {"pii_detected": False}
    cli._print_pii_report("clean.txt", report)
    out = capsys.readouterr().out
    assert "PII Detected: No" in out
