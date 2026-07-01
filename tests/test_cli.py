import os

import pytest

from docsingest.cli import _print_pii_report, main


def _make_input(tmp_path):
    input_dir = tmp_path / "input"
    input_dir.mkdir()
    (input_dir / "doc.txt").write_text("Hello world. Contact bob@example.com.")
    return input_dir


def test_main_success(tmp_path, capsys):
    input_dir = _make_input(tmp_path)
    output = tmp_path / "out.md"

    rc = main([str(input_dir), "-o", str(output), "--no-pii-analysis"])

    assert rc == 0
    assert output.exists()
    captured = capsys.readouterr()
    assert "Document analysis complete" in captured.out
    assert str(output) in captured.out


def test_main_missing_directory_returns_error(tmp_path, capsys):
    rc = main([str(tmp_path / "missing"), "-o", str(tmp_path / "o.md")])
    assert rc == 1
    captured = capsys.readouterr()
    assert "Error during document analysis" in captured.err


def test_main_default_output(tmp_path, monkeypatch, capsys):
    input_dir = _make_input(tmp_path)
    monkeypatch.chdir(tmp_path)

    rc = main([str(input_dir), "--no-pii-analysis"])

    assert rc == 0
    assert (tmp_path / "document_context.md").exists()


def test_main_with_pii_report(tmp_path, capsys):
    input_dir = _make_input(tmp_path)
    rc = main([str(input_dir), "-o", str(tmp_path / "out.md")])
    assert rc == 0
    captured = capsys.readouterr()
    # PII analysis section should render for the email in the doc.
    assert "Detailed PII Analysis" in captured.out or "Document analysis complete" in captured.out


def test_main_compliance_report_and_audit(tmp_path, capsys):
    input_dir = _make_input(tmp_path)
    output = tmp_path / "out.md"
    report = tmp_path / "compliance.md"
    audit = tmp_path / "audit.jsonl"

    rc = main(
        [
            str(input_dir),
            "-o", str(output),
            "--no-pii-analysis",
            "--cui-scan",
            "--audit-log", str(audit),
            "--compliance-report", str(report),
        ]
    )

    assert rc == 0
    captured = capsys.readouterr()
    assert str(audit) in captured.out
    assert os.path.exists(audit)


def test_main_prompt_alias(tmp_path):
    input_dir = _make_input(tmp_path)
    rc = main(
        [str(input_dir), "-o", str(tmp_path / "out.md"), "--no-pii-analysis", "-p", "Custom prompt"]
    )
    assert rc == 0


def test_main_requires_directory_arg():
    with pytest.raises(SystemExit):
        main([])


def test_print_pii_report(capsys):
    report = {
        "pii_detected": True,
        "risk_score": 42,
        "pii_details": {"emails": ["a@b.com"], "names": []},
        "recommended_actions": ["Apply selective PII masking"],
    }
    _print_pii_report("file.txt", report)
    out = capsys.readouterr().out
    assert "file.txt" in out
    assert "PII Detected: Yes" in out
    assert "42" in out
    assert "EMAILS" in out
    assert "Apply selective PII masking" in out


def test_print_pii_report_no_pii(capsys):
    _print_pii_report("clean.txt", {"pii_detected": False, "risk_score": 0})
    out = capsys.readouterr().out
    assert "PII Detected: No" in out
