import os

import pytest

from docsingest.cli import main, _print_pii_report


@pytest.fixture
def docs_dir(tmp_path):
    (tmp_path / "a.txt").write_text("Contact john@example.com or call 555-123-4567.")
    (tmp_path / "b.md").write_text("# Notes\nPlain content here.")
    return tmp_path


def test_main_basic(docs_dir, tmp_path, capsys):
    output = tmp_path / "out.md"
    rc = main([str(docs_dir), "-o", str(output), "--no-pii-analysis"])
    assert rc == 0
    assert output.exists()
    captured = capsys.readouterr()
    assert "Document analysis complete" in captured.out


def test_main_with_pii(docs_dir, tmp_path, capsys):
    output = tmp_path / "out.md"
    rc = main([str(docs_dir), "-o", str(output)])
    assert rc == 0
    captured = capsys.readouterr()
    # PII was present (email/phone), so a detailed PII section is printed.
    assert "Detailed PII Analysis" in captured.out


def test_main_nonexistent_directory(tmp_path):
    missing = tmp_path / "does_not_exist"
    rc = main([str(missing)])
    assert rc == 1


def test_main_compress(docs_dir, tmp_path):
    output = tmp_path / "out.md"
    rc = main(
        [
            str(docs_dir),
            "-o",
            str(output),
            "--no-pii-analysis",
            "--compress",
            "--compression-level",
            "0.5",
        ]
    )
    assert rc == 0
    assert output.exists()


def test_main_verbose(docs_dir, tmp_path):
    output = tmp_path / "out.md"
    rc = main([str(docs_dir), "-o", str(output), "--no-pii-analysis", "-v"])
    assert rc == 0


def test_main_cui_scan_and_reports(docs_dir, tmp_path, capsys):
    output = tmp_path / "out.md"
    audit = tmp_path / "audit.jsonl"
    report = tmp_path / "compliance.md"
    (docs_dir / "cui.txt").write_text("CUI//SP-PRVCY document with FOUO markings.")

    rc = main(
        [
            str(docs_dir),
            "-o",
            str(output),
            "--no-pii-analysis",
            "--cui-scan",
            "--audit-log",
            str(audit),
            "--compliance-report",
            str(report),
        ]
    )
    assert rc == 0
    assert audit.exists()
    captured = capsys.readouterr()
    assert "Audit trail" in captured.out


def test_main_defense_mode(docs_dir, tmp_path):
    output = tmp_path / "out.md"
    rc = main([str(docs_dir), "-o", str(output), "--defense-mode"])
    assert rc == 0
    assert output.exists()


def test_main_uses_prompt_flag(docs_dir, tmp_path):
    output = tmp_path / "out.md"
    rc = main(
        [str(docs_dir), "-o", str(output), "--no-pii-analysis", "-p", "Custom prompt"]
    )
    assert rc == 0


def test_print_pii_report(capsys):
    report = {
        "pii_detected": True,
        "risk_score": 55,
        "pii_details": {"emails": ["a@b.com"], "ssn": ["123-45-6789"]},
        "recommended_actions": ["Perform PII redaction"],
    }
    _print_pii_report("file.txt", report)
    out = capsys.readouterr().out
    assert "file.txt" in out
    assert "PII Detected: Yes" in out
    assert "Risk Score: 55" in out
    assert "EMAILS" in out
    assert "Perform PII redaction" in out


def test_print_pii_report_no_pii(capsys):
    report = {"pii_detected": False, "risk_score": 0}
    _print_pii_report("clean.txt", report)
    out = capsys.readouterr().out
    assert "PII Detected: No" in out
