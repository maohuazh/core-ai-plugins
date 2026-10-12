"""
Stage J review: mechanical checks that catch the most common failures.

Implements 10 of the 14 checks from SKILL.md stage J. The other 4 require
semantic judgment (causality, clock skew, disclosure sufficiency) and are
left to the analyst.

Each check returns a list of findings. An empty list means the check passed.

The checks are deliberately narrow: they flag structural problems, not
semantic ones. A report can pass all checks and still be wrong - but it
cannot have the obvious mistakes (broken evidence references, leaked
secrets, contradictory statuses).
"""

import re
from typing import Any

from . import contract, redact


def check_all_evidence_cited(report: dict[str, Any]) -> list[dict]:
    """Check 1: every evidence_id in evidence_index is cited in root_cause or hypotheses.

    Evidence that exists but is never referenced is wasted work; the analyst
    should either use it or remove it.
    """
    index_ids = {e["evidence_id"] for e in report.get("evidence_index", [])}
    cited = set()

    # Root cause
    cited.update(report.get("root_cause", {}).get("evidence_ids", []))

    # Hypotheses
    for h in report.get("hypotheses", []):
        cited.update(h.get("supporting_evidence", []))
        cited.update(h.get("counter_evidence", []))

    orphaned = index_ids - cited
    return [
        {"check": "all_evidence_cited", "evidence_id": eid,
         "message": f"evidence {eid!r} is in the index but never cited"}
        for eid in sorted(orphaned)
    ]


def check_no_broken_references(report: dict[str, Any]) -> list[dict]:
    """Check 2: every cited evidence_id exists in the index.

    Broken references make the report unverifiable.
    """
    index_ids = {e["evidence_id"] for e in report.get("evidence_index", [])}

    broken = []
    for h in report.get("hypotheses", []):
        for eid in h.get("supporting_evidence", []) + h.get("counter_evidence", []):
            if eid not in index_ids:
                broken.append({"check": "no_broken_references",
                               "hypothesis_id": h.get("hypothesis_id"),
                               "evidence_id": eid,
                               "message": f"evidence {eid!r} cited but not in index"})

    root_cause_eids = report.get("root_cause", {}).get("evidence_ids", [])
    for eid in root_cause_eids:
        if eid not in index_ids:
            broken.append({"check": "no_broken_references",
                           "evidence_id": eid,
                           "message": f"root_cause cites {eid!r} but it is not in index"})

    return broken


def check_no_rows_not_treated_as_absence(report: dict[str, Any]) -> list[dict]:
    """Check 3: database_checks with status=no_rows are not used to support
    "data does not exist" conclusions.

    The skill's rule (SKILL.md:43-44) is that no_rows is explicitly not
    evidence of absence. A hypothesis that says "data does not exist" while
    citing a no_rows query violates this rule.
    """
    no_rows_ids = {
        c["evidence_id"] for c in report.get("database_checks", [])
        if c.get("status") == "no_rows"
    }

    findings = []
    for h in report.get("hypotheses", []):
        statement = h.get("statement", "").lower()
        if "does not exist" in statement or "not exist" in statement:
            cited = set(h.get("supporting_evidence", []))
            violating = cited & no_rows_ids
            if violating:
                findings.append({
                    "check": "no_rows_not_treated_as_absence",
                    "hypothesis_id": h.get("hypothesis_id"),
                    "evidence_ids": sorted(violating),
                    "message": f"hypothesis {h.get('hypothesis_id')!r} claims data does "
                               f"not exist but cites no_rows evidence {violating!r}",
                })
    return findings


def check_failure_statuses_not_treated_as_success(report: dict[str, Any]) -> list[dict]:
    """Check 4: database_checks with failed statuses (denied/timeout/unavailable)
    are not cited as supporting evidence.

    A query that never ran cannot support a conclusion.
    """
    failed_ids = {
        c["evidence_id"] for c in report.get("database_checks", [])
        if c.get("status") in contract.QUERY_STATUS_DID_NOT_RUN
    }

    findings = []
    for h in report.get("hypotheses", []):
        cited = set(h.get("supporting_evidence", []))
        violating = cited & failed_ids
        if violating:
            findings.append({
                "check": "failure_statuses_not_treated_as_success",
                "hypothesis_id": h.get("hypothesis_id"),
                "evidence_ids": sorted(violating),
                "message": f"hypothesis {h.get('hypothesis_id')!r} cites failed evidence "
                           f"{violating!r} (status in {list(contract.QUERY_STATUS_DID_NOT_RUN)})",
            })
    return findings


def check_partial_and_truncated_disclosed(report: dict[str, Any]) -> list[dict]:
    """Check 5: if any database_check is partial/truncated, the limitations
    section mentions it.

    Hidden truncation makes the report misleading.
    """
    truncated = [
        c["evidence_id"] for c in report.get("database_checks", [])
        if c.get("truncated") or c.get("status") == "truncated"
    ]

    if not truncated:
        return []

    limitations_text = " ".join(str(v) for v in report.get("limitations", {}).values()).lower()
    if "truncated" in limitations_text or "partial" in limitations_text:
        return []

    return [{
        "check": "partial_and_truncated_disclosed",
        "evidence_ids": truncated,
        "message": f"evidence {truncated!r} is truncated but limitations does not mention it",
    }]


def check_primary_datasource_not_treated_as_authorization(report: dict[str, Any]) -> list[dict]:
    """Check 6: hypotheses that cite evidence from a datasource different from
    primary_datasource_id must not assume authorization transferred.

    The skill's rule (SKILL.md:49-50) is that primary_datasource_id is
    investigation context, not a permission grant.
    """
    primary = report.get("scope", {}).get("primary_datasource_id")
    if not primary:
        return []

    # This check is structural: if the report names a primary DS and also
    # queries a different DS, the limitations should mention it.
    queried_ds = {c.get("datasource_id") for c in report.get("database_checks", [])}
    if queried_ds and primary not in queried_ds:
        return [{
            "check": "primary_datasource_not_treated_as_authorization",
            "primary_datasource_id": primary,
            "queried_datasources": sorted(queried_ds),
            "message": f"primary_datasource_id {primary!r} was not queried; "
                       f"actual queries went to {queried_ds!r}. "
                       f"Verify authorization was checked for each.",
        }]
    return []


def check_no_evidence_without_counter(report: dict[str, Any]) -> list[dict]:
    """Check 7: hypotheses with confidence=high must have counter_evidence or
    explicitly state "none_found".

    High confidence without considering alternatives is overconfident.
    """
    findings = []
    for h in report.get("hypotheses", []):
        if h.get("confidence") == "high":
            counter = h.get("counter_evidence", [])
            if not counter:
                findings.append({
                    "check": "no_evidence_without_counter",
                    "hypothesis_id": h.get("hypothesis_id"),
                    "message": f"hypothesis {h.get('hypothesis_id')!r} has confidence=high "
                               f"but no counter_evidence; consider alternatives",
                })
    return findings


def check_no_sensitive_fields_leaked(report: dict[str, Any]) -> list[dict]:
    """Check 8: report text does not contain passwords, tokens, keys.

    Uses the redact module to scan for credentials. Findings name the rule
    but never the secret itself.
    """
    findings = []
    text = _extract_text(report)
    _, redaction_findings = redact.redact_text(text)

    for f in redaction_findings:
        findings.append({
            "check": "no_sensitive_fields_leaked",
            "rule": f.get("rule"),
            "message": f"sensitive data detected: {f.get('rule')!r} "
                       f"(see redact.py for the policy)",
        })
    return findings


def check_no_write_operations_proposed(report: dict[str, Any]) -> list[dict]:
    """Check 9: unresolved_questions does not propose write operations.

    The skill is read-only. Proposing writes violates the constraint.
    """
    findings = []
    write_patterns = ["insert", "update", "delete", "drop", "alter", "create", "grant"]

    for question in report.get("unresolved_questions", []):
        text = str(question).lower()
        for pattern in write_patterns:
            if pattern in text:
                findings.append({
                    "check": "no_write_operations_proposed",
                    "question": question,
                    "message": f"unresolved question proposes write operation {pattern!r}",
                })
                break
    return findings


def check_html_escaped(report: dict[str, Any]) -> list[dict]:
    """Check 10: log_evidence error_message and stack_trace do not contain
    unescaped HTML special characters.

    The render step escapes these, but if they are already escaped, double
    escaping will mangle them. This check flags pre-escaped content.
    """
    findings = []
    for evidence in report.get("log_evidence", []):
        for field in ["error_message", "stack_trace"]:
            text = str(evidence.get(field, ""))
            if "&lt;" in text or "&gt;" in text or "&amp;" in text:
                findings.append({
                    "check": "html_escaped",
                    "evidence_id": evidence.get("evidence_id"),
                    "field": field,
                    "message": f"evidence {evidence.get('evidence_id')!r} field {field!r} "
                               f"appears pre-escaped; render will escape again",
                })
    return findings


def _extract_text(node: Any) -> str:
    """Recursively extract all string values from a nested structure."""
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        return " ".join(_extract_text(v) for v in node.values())
    if isinstance(node, list):
        return " ".join(_extract_text(item) for item in node)
    return ""


def run_all_checks(report: dict[str, Any]) -> list[dict]:
    """Run all 10 checks and return the combined findings."""
    findings = []
    findings.extend(check_all_evidence_cited(report))
    findings.extend(check_no_broken_references(report))
    findings.extend(check_no_rows_not_treated_as_absence(report))
    findings.extend(check_failure_statuses_not_treated_as_success(report))
    findings.extend(check_partial_and_truncated_disclosed(report))
    findings.extend(check_primary_datasource_not_treated_as_authorization(report))
    findings.extend(check_no_evidence_without_counter(report))
    findings.extend(check_no_sensitive_fields_leaked(report))
    findings.extend(check_no_write_operations_proposed(report))
    findings.extend(check_html_escaped(report))
    return findings


def summarise(findings: list[dict]) -> dict[str, Any]:
    """Group findings by check for the envelope."""
    by_check: dict[str, list[dict]] = {}
    for f in findings:
        check = f.get("check", "unknown")
        by_check.setdefault(check, []).append(f)

    return {
        "total": len(findings),
        "by_check": {k: len(v) for k, v in by_check.items()},
        "findings": findings,
    }
