import os

import pytest

from docsingest import cli
from docsingest.cli import _print_pii_report, main


def _write(path, content):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def test_main_basic_no_pii(tmp_path, capsys):
    input_dir = tmp_path / "docs"
    input_dir.mkdir()
    _write(str(input_dir / "a.txt"), "Hello world.")
    output = tmp_path / "out.md"

    rc = main([str(input_dir), "-o", str(output), "--no-pii-analysis"])

    assert rc == 0
    assert output.exists()
    captured = capsys.readouterr()
    assert "Document analysis complete" in captured.out


def test_main_with_pii_reports(tmp_path, capsys):
    input_dir = tmp_path / "docs"
    input_dir.mkdir()
    _write(str(input_dir / "pii.txt"), "Email john.doe@example.com and SSN 123-45-6789.")
    output = tmp_path / "out.md"

    rc = main([str(input_dir), "-o", str(output)])

    assert rc == 0
    out = capsys.readouterr().out
    assert "Detailed PII Analysis" in out


def test_main_error_returns_nonzero(tmp_path, monkeypatch, capsys):
    def boom(*args, **kwargs):
        raise ValueError("kaboom")

    monkeypatch.setattr(cli, "ingest", boom)
    rc = main([str(tmp_path), "--no-pii-analysis"])
    assert rc == 1
    assert "kaboom" in capsys.readouterr().err


def test_main_defense_mode_enables_all_compliance(tmp_path, monkeypatch):
    captured_kwargs = {}

    def fake_ingest(directory, **kwargs):
        captured_kwargs.update(kwargs)
        return ("summary", "tree", {}, {})

    monkeypatch.setattr(cli, "ingest", fake_ingest)

    rc = main([str(tmp_path), "--defense-mode", "-o", str(tmp_path / "o.md")])

    assert rc == 0
    assert captured_kwargs["cui_scan"] is True
    assert captured_kwargs["sanitize"] is True
    assert captured_kwargs["export_control"] is True
    assert captured_kwargs["enhanced_pii"] is True


def test_main_individual_compliance_flags(tmp_path, monkeypatch):
    captured_kwargs = {}

    def fake_ingest(directory, **kwargs):
        captured_kwargs.update(kwargs)
        return ("summary", "tree", {}, {})

    monkeypatch.setattr(cli, "ingest", fake_ingest)

    main([str(tmp_path), "--cui-scan", "--no-pii-analysis", "-o", str(tmp_path / "o.md")])

    assert captured_kwargs["cui_scan"] is True
    assert captured_kwargs["sanitize"] is False
    assert captured_kwargs["export_control"] is False
    assert captured_kwargs["enhanced_pii"] is False
    assert captured_kwargs["pii_analysis"] is False


def test_main_reports_extra_output_paths(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ingest", lambda directory, **kwargs: ("s", "t", {}, {}))

    audit = tmp_path / "audit.jsonl"
    report = tmp_path / "report.md"
    main(
        [
            str(tmp_path),
            "--no-pii-analysis",
            "-o", str(tmp_path / "o.md"),
            "--audit-log", str(audit),
            "--compliance-report", str(report),
        ]
    )
    out = capsys.readouterr().out
    assert f"Compliance report: {report}" in out
    assert f"Audit trail: {audit}" in out


def test_main_prompt_flag_overrides_agent(tmp_path, monkeypatch):
    captured = {}

    def fake_ingest(directory, **kwargs):
        captured.update(kwargs)
        return ("s", "t", {}, {})

    monkeypatch.setattr(cli, "ingest", fake_ingest)
    main([str(tmp_path), "--prompt", "custom prompt", "--no-pii-analysis", "-o", str(tmp_path / "o.md")])
    assert captured["agent_prompt"] == "custom prompt"


def test_print_pii_report(capsys):
    report = {
        "pii_detected": True,
        "risk_score": 80,
        "pii_details": {"emails": ["a@b.com"]},
        "recommended_actions": ["URGENT: Immediate redaction"],
    }
    _print_pii_report("file.txt", report)
    out = capsys.readouterr().out
    assert "file.txt" in out
    assert "PII Detected: Yes" in out
    assert "EMAILS" in out
    assert "URGENT" in out


def test_print_pii_report_no_pii(capsys):
    _print_pii_report("clean.txt", {"pii_detected": False, "risk_score": 0})
    out = capsys.readouterr().out
    assert "PII Detected: No" in out
