import os

import pytest

from docsingest.cli import _print_pii_report, main


@pytest.fixture
def docs_dir(tmp_path):
    (tmp_path / "a.txt").write_text(
        "Contact Alice at alice@example.com or 555-123-4567."
    )
    (tmp_path / "b.md").write_text("# Notes\n\nNothing sensitive here.")
    return tmp_path


def test_main_success_no_pii(docs_dir, tmp_path, capsys):
    output = str(tmp_path / "out.md")
    rc = main([str(docs_dir), "-o", output, "--no-pii-analysis"])
    assert rc == 0
    assert os.path.exists(output)
    captured = capsys.readouterr()
    assert "Document analysis complete" in captured.out


def test_main_missing_directory_returns_error(tmp_path, capsys):
    rc = main([str(tmp_path / "missing"), "--no-pii-analysis"])
    assert rc == 1
    captured = capsys.readouterr()
    assert "Error during document analysis" in captured.err


def test_main_with_pii_analysis_prints_report(docs_dir, tmp_path, capsys):
    output = str(tmp_path / "out.md")
    rc = main([str(docs_dir), "-o", output])
    assert rc == 0
    captured = capsys.readouterr()
    # PII was present in a.txt, so a detailed report section is printed.
    assert "Detailed PII Analysis" in captured.out


def test_main_cui_scan_flag(docs_dir, tmp_path, capsys):
    output = str(tmp_path / "out.md")
    rc = main([str(docs_dir), "-o", output, "--no-pii-analysis", "--cui-scan"])
    assert rc == 0


def test_main_audit_and_compliance_report_paths(docs_dir, tmp_path, capsys):
    output = str(tmp_path / "out.md")
    audit = str(tmp_path / "audit.jsonl")
    report = str(tmp_path / "compliance.md")
    rc = main(
        [
            str(docs_dir),
            "-o",
            output,
            "--no-pii-analysis",
            "--export-control",
            "--audit-log",
            audit,
            "--compliance-report",
            report,
        ]
    )
    assert rc == 0
    captured = capsys.readouterr()
    assert "Audit trail" in captured.out


def test_main_verbose_and_compress(docs_dir, tmp_path):
    output = str(tmp_path / "out.md")
    rc = main(
        [
            str(docs_dir),
            "-o",
            output,
            "--no-pii-analysis",
            "--verbose",
            "--compress",
            "--compression-level",
            "0.5",
        ]
    )
    assert rc == 0


def test_main_custom_agent_prompt(docs_dir, tmp_path):
    output = str(tmp_path / "out.md")
    rc = main(
        [str(docs_dir), "-o", output, "--no-pii-analysis", "--agent", "Custom Agent"]
    )
    assert rc == 0


def test_print_pii_report_full(capsys):
    report = {
        "pii_detected": True,
        "risk_score": 80,
        "pii_details": {"emails": ["x@y.com"], "ssn": []},
        "recommended_actions": ["Redact immediately"],
    }
    _print_pii_report("secret.txt", report)
    out = capsys.readouterr().out
    assert "secret.txt" in out
    assert "PII Detected: Yes" in out
    assert "Risk Score: 80" in out
    assert "EMAILS" in out
    assert "Redact immediately" in out


def test_print_pii_report_no_pii(capsys):
    report = {"pii_detected": False, "risk_score": 0, "pii_details": {}}
    _print_pii_report("clean.txt", report)
    out = capsys.readouterr().out
    assert "PII Detected: No" in out


def test_main_requires_directory_argument():
    with pytest.raises(SystemExit):
        main([])
