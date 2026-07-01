"""Tests for the compliance pipeline and reporting inside ingest.py."""

import os

import pytest

from docsingest.ingest import (
    COMPLIANCE_AVAILABLE,
    _build_compliance_summary,
    _run_compliance_pipeline,
    _write_compliance_report,
    ingest,
)

pytestmark = pytest.mark.skipif(
    not COMPLIANCE_AVAILABLE, reason="compliance modules not installed"
)


@pytest.fixture
def sensitive_dir(tmp_path):
    (tmp_path / "cui.txt").write_text(
        "CONTROLLED UNCLASSIFIED INFORMATION\n"
        "This document is marked CUI//SP-PRVCY.\n"
        "SSN: 123-45-6789. Email: jane.doe@agency.gov.\n"
        "USML Category IV guided missiles and launch vehicles."
    )
    return tmp_path


def test_run_compliance_pipeline_all_modules(sensitive_dir):
    from docsingest.ingest import ingest_documents

    context = ingest_documents(str(sensitive_dir))
    results = _run_compliance_pipeline(
        input_directory=str(sensitive_dir),
        document_context=context,
        cui_scan=True,
        sanitize=True,
        export_control=True,
        enhanced_pii=True,
    )
    assert set(results.keys()) == {
        "cui",
        "enhanced_pii",
        "sanitization",
        "export_control",
    }
    # CUI markings and export-control terms should be detected
    assert results["cui"]
    assert results["export_control"]


def test_ingest_defense_mode_end_to_end(sensitive_dir, tmp_path):
    output = str(tmp_path / "out.md")
    report = str(tmp_path / "compliance.md")
    audit = str(tmp_path / "audit.jsonl")

    summary, tree, content, pii_reports = ingest(
        input_directory=str(sensitive_dir),
        output_file=output,
        pii_analysis=True,
        cui_scan=True,
        sanitize=True,
        export_control=True,
        enhanced_pii=True,
        audit_log_path=audit,
        compliance_report_path=report,
    )

    assert "Defense Compliance Summary" in summary
    assert os.path.exists(output)
    assert os.path.exists(report)
    assert os.path.exists(audit)


def test_build_compliance_summary_empty():
    results = {
        "cui": {},
        "enhanced_pii": {},
        "sanitization": {},
        "export_control": {},
    }
    out = _build_compliance_summary(results)
    assert "No compliance findings detected." in out


def test_build_compliance_summary_with_findings():
    results = {
        "cui": {"a.txt": {"cui_detected": True, "risk_score": 40}},
        "enhanced_pii": {
            "a.txt": {"total_findings": 3, "risk_score": 55},
        },
        "sanitization": {
            "a.txt": {
                "macros_detected": True,
                "hidden_content_detected": False,
            },
        },
        "export_control": {
            "a.txt": {"itar_findings": 2, "ear_findings": 0},
        },
    }
    out = _build_compliance_summary(results)
    assert "CUI Detection" in out
    assert "Enhanced PII/PHI Detection" in out
    assert "Document Sanitization" in out
    assert "Export Control Screening" in out


def test_write_compliance_report_creates_sections(tmp_path):
    report_path = str(tmp_path / "report.md")
    results = {
        "cui": {
            "a.txt": {
                "cui_detected": True,
                "classification_detected": False,
                "risk_score": 40,
                "findings_count": 2,
                "marking_deficiencies": ["missing banner"],
                "handling_recommendations": ["apply CUI banner"],
                "nist_controls": ["3.1.1"],
            }
        },
        "enhanced_pii": {
            "a.txt": {
                "total_findings": 3,
                "risk_score": 55,
                "detections_by_category": {"SSN": 1},
                "detections_by_regulation": {"HIPAA": 1},
                "remediation_actions": ["redact SSN"],
            }
        },
        "sanitization": {
            "a.txt": {
                "risk_score": 20,
                "macros_detected": True,
                "hidden_content_detected": False,
                "sha256": "abc123",
                "findings_by_type": {"macro": 1},
                "metadata_stripped": {"author": "someone"},
            }
        },
        "export_control": {
            "a.txt": {
                "itar_findings": 1,
                "ear_findings": 0,
                "risk_score": 60,
                "usml_categories": ["IV"],
                "eccn_patterns": ["9A004"],
                "controlled_technologies": ["propulsion"],
                "classification_recommendations": ["ITAR review"],
            }
        },
    }
    _write_compliance_report(report_path, results)
    text = open(report_path).read()
    assert "# Defense Compliance Report" in text
    assert "CUI Detection Results" in text
    assert "Enhanced PII/PHI Detection Results" in text
    assert "Document Sanitization Results" in text
    assert "Export Control Screening Results" in text
    assert "missing banner" in text
    assert "9A004" in text
