"""Tests for the docsingest command-line interface."""

import os

import pytest

from docsingest import cli


@pytest.fixture
def docs_dir(tmp_path):
    (tmp_path / "a.txt").write_text("Contact john@example.com here.", encoding="utf-8")
    (tmp_path / "b.md").write_text("# Notes\n\nPlain body text.", encoding="utf-8")
    return tmp_path


def test_main_success(docs_dir, tmp_path, capsys):
    output = tmp_path / "out.md"
    rc = cli.main([str(docs_dir), "-o", str(output), "--no-pii-analysis"])
    assert rc == 0
    assert output.exists()
    captured = capsys.readouterr()
    assert "Document analysis complete" in captured.out


def test_main_with_pii_report(docs_dir, tmp_path, capsys):
    output = tmp_path / "out.md"
    rc = cli.main([str(docs_dir), "-o", str(output)])
    assert rc == 0
    captured = capsys.readouterr()
    # PII analysis runs and prints the detailed section header.
    assert "Detailed PII Analysis" in captured.out


def test_main_missing_directory_returns_error(tmp_path):
    # Writing output to a nonexistent nested dir triggers the failure path.
    bad_output = tmp_path / "nope" / "out.md"
    rc = cli.main([str(tmp_path), "-o", str(bad_output)])
    assert rc == 1


def test_main_verbose_and_compress(docs_dir, tmp_path):
    output = tmp_path / "out.md"
    rc = cli.main(
        [
            str(docs_dir),
            "-o",
            str(output),
            "--no-pii-analysis",
            "--verbose",
            "--compress",
            "--compression-level",
            "0.4",
        ]
    )
    assert rc == 0
    assert output.exists()


def test_main_requires_directory_argument():
    with pytest.raises(SystemExit):
        cli.main([])


def test_main_agent_and_prompt_flags(docs_dir, tmp_path):
    output = tmp_path / "out.md"
    rc = cli.main(
        [str(docs_dir), "-o", str(output), "--no-pii-analysis", "--agent", "Officer"]
    )
    assert rc == 0


def test_main_compliance_report_and_audit_log(docs_dir, tmp_path, capsys):
    output = tmp_path / "out.md"
    report = tmp_path / "compliance.md"
    audit = tmp_path / "audit.jsonl"
    rc = cli.main(
        [
            str(docs_dir),
            "-o",
            str(output),
            "--no-pii-analysis",
            "--cui-scan",
            "--compliance-report",
            str(report),
            "--audit-log",
            str(audit),
        ]
    )
    assert rc == 0
    captured = capsys.readouterr()
    assert "Compliance report" in captured.out
    assert "Audit trail" in captured.out
    assert audit.exists()


def test_print_pii_report_outputs_details(capsys):
    report = {
        "pii_detected": True,
        "risk_score": 42,
        "pii_details": {"emails": ["a@b.com"], "ssn": ["123-45-6789"]},
        "recommended_actions": ["Redact now"],
    }
    cli._print_pii_report("secret.txt", report)
    out = capsys.readouterr().out
    assert "secret.txt" in out
    assert "PII Detected: Yes" in out
    assert "Redact now" in out


def test_print_pii_report_no_pii(capsys):
    report = {"pii_detected": False, "risk_score": 0}
    cli._print_pii_report("clean.txt", report)
    out = capsys.readouterr().out
    assert "PII Detected: No" in out


def test_module_main_entrypoint(docs_dir, tmp_path, monkeypatch):
    """Exercise __main__.py so `python -m docsingest` is covered."""
    import runpy

    output = tmp_path / "out.md"
    monkeypatch.setattr(
        "sys.argv",
        ["docsingest", str(docs_dir), "-o", str(output), "--no-pii-analysis"],
    )
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("docsingest.__main__", run_name="__main__")
    assert exc.value.code == 0
