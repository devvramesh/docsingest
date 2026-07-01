import pytest

from docsingest import cli
from docsingest.cli import main, _print_pii_report


def _write_sample(tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "a.txt").write_text("plain text without pii", encoding="utf-8")
    return d


def test_main_success(tmp_path, capsys):
    docs = _write_sample(tmp_path)
    out = tmp_path / "context.md"

    code = main([str(docs), "-o", str(out), "--no-pii-analysis"])

    assert code == 0
    assert out.exists()
    captured = capsys.readouterr()
    assert "Document analysis complete" in captured.out


def test_main_missing_directory_returns_error_code(tmp_path, capsys):
    missing = tmp_path / "nope"

    code = main([str(missing), "--no-pii-analysis"])

    assert code == 1
    captured = capsys.readouterr()
    assert "Error during document analysis" in captured.err


def test_main_requires_directory_argument():
    # argparse should exit (SystemExit) when the positional arg is missing.
    with pytest.raises(SystemExit):
        main([])


def test_main_defense_mode_sets_all_flags(tmp_path, monkeypatch):
    docs = _write_sample(tmp_path)
    out = tmp_path / "ctx.md"

    captured_kwargs = {}

    def fake_ingest(directory, **kwargs):
        captured_kwargs.update(kwargs)
        return ("summary", "tree", {}, {})

    monkeypatch.setattr(cli, "ingest", fake_ingest)

    code = main([str(docs), "-o", str(out), "--defense-mode"])

    assert code == 0
    assert captured_kwargs["cui_scan"] is True
    assert captured_kwargs["sanitize"] is True
    assert captured_kwargs["export_control"] is True
    assert captured_kwargs["enhanced_pii"] is True


def test_main_prints_pii_reports(tmp_path, monkeypatch, capsys):
    docs = _write_sample(tmp_path)
    out = tmp_path / "ctx.md"

    report = {
        "pii_detected": True,
        "risk_score": 80,
        "pii_details": {"emails": ["a@b.com"]},
        "recommended_actions": ["Immediate redaction"],
    }

    def fake_ingest(directory, **kwargs):
        return ("summary", "tree", {}, {"a.txt": report})

    monkeypatch.setattr(cli, "ingest", fake_ingest)

    code = main([str(docs), "-o", str(out)])

    assert code == 0
    captured = capsys.readouterr()
    assert "Detailed PII Analysis" in captured.out
    assert "a.txt" in captured.out
    assert "Immediate redaction" in captured.out


def test_main_reports_audit_and_compliance_paths(
    tmp_path, monkeypatch, capsys
):
    docs = _write_sample(tmp_path)
    out = tmp_path / "ctx.md"
    audit = tmp_path / "audit.log"
    report = tmp_path / "report.md"

    def fake_ingest(directory, **kwargs):
        return ("summary", "tree", {}, {})

    monkeypatch.setattr(cli, "ingest", fake_ingest)

    code = main([
        str(docs),
        "-o", str(out),
        "--no-pii-analysis",
        "--audit-log", str(audit),
        "--compliance-report", str(report),
    ])

    assert code == 0
    captured = capsys.readouterr()
    assert str(audit) in captured.out
    assert str(report) in captured.out


def test_print_pii_report_no_pii(capsys):
    _print_pii_report("clean.txt", {"pii_detected": False, "risk_score": 0})
    captured = capsys.readouterr()
    assert "clean.txt" in captured.out
    assert "PII Detected: No" in captured.out
