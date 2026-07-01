"""Tests for the compliance pipeline wiring inside ingest()."""

import os

import pytest

from docsingest import ingest
from docsingest.ingest import (
    _build_compliance_summary,
    _write_compliance_report,
    extract_text_from_pptx,
    extract_text_from_xls,
    extract_text_from_xlsx,
)

SENSITIVE_TEXT = (
    "CONTROLLED UNCLASSIFIED INFORMATION\n"
    "Employee SSN: 123-45-6789 and email jane.doe@example.com.\n"
    "This document references ITAR USML Category I firearms technical data.\n"
    "ECCN 3A001 hardware is discussed. <script>steal()</script>\n"
    "Visit http://10.0.0.5/exfil?data=secret for the payload.\n"
)


@pytest.fixture
def sensitive_dir(tmp_path):
    (tmp_path / "classified.txt").write_text(SENSITIVE_TEXT, encoding="utf-8")
    return tmp_path


def test_ingest_defense_mode_produces_compliance_summary(sensitive_dir, tmp_path):
    output = tmp_path / "out.md"
    summary, _, _, _ = ingest(
        input_directory=str(sensitive_dir),
        output_file=str(output),
        pii_analysis=False,
        cui_scan=True,
        sanitize=True,
        export_control=True,
        enhanced_pii=True,
    )
    assert "Defense Compliance Summary" in summary


def test_ingest_writes_compliance_report(sensitive_dir, tmp_path):
    output = tmp_path / "out.md"
    report = tmp_path / "report.md"
    ingest(
        input_directory=str(sensitive_dir),
        output_file=str(output),
        pii_analysis=False,
        cui_scan=True,
        sanitize=True,
        export_control=True,
        enhanced_pii=True,
        compliance_report_path=str(report),
    )
    assert report.exists()
    body = report.read_text(encoding="utf-8")
    assert "Defense Compliance Report" in body


def test_ingest_writes_audit_log(sensitive_dir, tmp_path):
    output = tmp_path / "out.md"
    audit = tmp_path / "audit.jsonl"
    ingest(
        input_directory=str(sensitive_dir),
        output_file=str(output),
        pii_analysis=False,
        cui_scan=True,
        audit_log_path=str(audit),
    )
    assert audit.exists()
    assert os.path.getsize(audit) > 0


def test_ingest_with_basic_pii_analysis(sensitive_dir, tmp_path):
    output = tmp_path / "out.md"
    _, _, _, pii_reports = ingest(
        input_directory=str(sensitive_dir),
        output_file=str(output),
        pii_analysis=True,
    )
    assert isinstance(pii_reports, dict)
    assert pii_reports  # SSN / email should be detected


def test_build_compliance_summary_empty():
    result = _build_compliance_summary({})
    assert "No compliance findings detected" in result


def test_build_compliance_summary_with_results():
    results = {
        "cui": {"a.txt": {"cui_detected": True, "risk_score": 50}},
        "enhanced_pii": {"a.txt": {"total_findings": 3, "risk_score": 40}},
        "sanitization": {"a.txt": {"macros_detected": True, "hidden_content_detected": False}},
        "export_control": {"a.txt": {"itar_findings": 2, "ear_findings": 1}},
    }
    summary = _build_compliance_summary(results)
    assert "CUI Detection" in summary
    assert "Enhanced PII/PHI Detection" in summary
    assert "Document Sanitization" in summary
    assert "Export Control Screening" in summary


def test_write_compliance_report_all_sections(tmp_path):
    results = {
        "cui": {
            "a.txt": {
                "cui_detected": True,
                "classification_detected": False,
                "risk_score": 55,
                "findings_count": 2,
                "marking_deficiencies": ["missing banner"],
                "handling_recommendations": ["apply CUI banner"],
                "nist_controls": ["3.1.1"],
            }
        },
        "enhanced_pii": {
            "a.txt": {
                "total_findings": 4,
                "risk_score": 60,
                "detections_by_category": {"ssn": 1},
                "detections_by_regulation": {"HIPAA": 1},
                "remediation_actions": ["redact ssn"],
            }
        },
        "sanitization": {
            "a.txt": {
                "risk_score": 30,
                "macros_detected": True,
                "hidden_content_detected": True,
                "sha256": "abc123",
                "findings_by_type": {"macro_script": 1},
                "metadata_stripped": {"author": "someone"},
            }
        },
        "export_control": {
            "a.txt": {
                "itar_findings": 1,
                "ear_findings": 1,
                "risk_score": 70,
                "usml_categories": ["I"],
                "eccn_patterns": ["3A001"],
                "controlled_technologies": ["encryption"],
                "classification_recommendations": ["review with export officer"],
            }
        },
    }
    report_path = tmp_path / "report.md"
    _write_compliance_report(str(report_path), results)
    body = report_path.read_text(encoding="utf-8")
    assert "CUI Detection Results" in body
    assert "Enhanced PII/PHI Detection Results" in body
    assert "Document Sanitization Results" in body
    assert "Export Control Screening Results" in body
    assert "3A001" in body


# --- spreadsheet / presentation extractors ---


def test_extract_xlsx(tmp_path):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["header1", "header2"])
    ws.append(["value1", 42])
    path = tmp_path / "data.xlsx"
    wb.save(str(path))

    out = extract_text_from_xlsx(str(path))
    assert "header1" in out
    assert "value1" in out
    assert "42" in out


def test_extract_xlsx_missing_file_returns_error_marker():
    assert extract_text_from_xlsx("/no/such/file.xlsx").startswith(
        "[Error extracting text"
    )


def test_extract_xls_missing_file_returns_error_marker():
    assert extract_text_from_xls("/no/such/file.xls").startswith(
        "[Error extracting text"
    )


def test_extract_pptx_missing_file_returns_error_marker():
    assert extract_text_from_pptx("/no/such/file.pptx").startswith(
        "[Error extracting text"
    )
