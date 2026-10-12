"""Render HTML report from report-data.json.

Generates a complete HTML document with:
- All 10 required sections from html-report-spec.md
- HTML escaping for all dynamic content
- CSP meta tag to block scripts
- Embedded CSS (no external resources)

The report is self-contained and can be opened directly in a browser.
"""

import html
import json
from pathlib import Path
from typing import Any


def escape(text: Any) -> str:
    """HTML-escape any value. None becomes empty string."""
    if text is None:
        return ""
    return html.escape(str(text), quote=True)


def render_css() -> str:
    """Embedded CSS following html-report-spec.md."""
    return """
:root {
  --bg: #ffffff;
  --fg: #1a1a1a;
  --border: #e0e0e0;
  --accent: #0066cc;
  --success: #28a745;
  --warning: #ffc107;
  --error: #dc3545;
  --muted: #6c757d;
  --code-bg: #f5f5f5;
}

@media (prefers-color-scheme: dark) {
  :root {
    --bg: #1a1a1a;
    --fg: #e0e0e0;
    --border: #444;
    --accent: #4da6ff;
    --success: #51cf66;
    --warning: #ffd43b;
    --error: #ff6b6b;
    --muted: #adb5bd;
    --code-bg: #2a2a2a;
  }
}

* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  line-height: 1.6;
  color: var(--fg);
  background: var(--bg);
  max-width: 1200px;
  margin: 0 auto;
  padding: 2rem;
}

h1, h2, h3, h4 {
  margin-top: 2rem;
  margin-bottom: 1rem;
  line-height: 1.3;
}

h1 { font-size: 2rem; border-bottom: 2px solid var(--border); padding-bottom: 0.5rem; }
h2 { font-size: 1.5rem; border-bottom: 1px solid var(--border); padding-bottom: 0.3rem; }
h3 { font-size: 1.25rem; }
h4 { font-size: 1.1rem; }

p { margin-bottom: 1rem; }

ul, ol { margin-bottom: 1rem; padding-left: 2rem; }

li { margin-bottom: 0.5rem; }

table {
  width: 100%;
  border-collapse: collapse;
  margin-bottom: 1.5rem;
  font-size: 0.95rem;
}

th, td {
  border: 1px solid var(--border);
  padding: 0.5rem;
  text-align: left;
}

th {
  background: var(--code-bg);
  font-weight: 600;
}

code {
  font-family: "SF Mono", Monaco, "Cascadia Code", "Roboto Mono", Consolas, monospace;
  background: var(--code-bg);
  padding: 0.1rem 0.3rem;
  border-radius: 3px;
  font-size: 0.9em;
}

pre {
  background: var(--code-bg);
  padding: 1rem;
  border-radius: 4px;
  overflow-x: auto;
  margin-bottom: 1rem;
  font-size: 0.9rem;
  line-height: 1.4;
}

pre code {
  background: none;
  padding: 0;
}

.badge {
  display: inline-block;
  padding: 0.2rem 0.5rem;
  border-radius: 3px;
  font-size: 0.85rem;
  font-weight: 600;
  text-transform: uppercase;
}

.badge-high { background: var(--success); color: white; }
.badge-medium { background: var(--warning); color: black; }
.badge-low { background: var(--muted); color: white; }
.badge-unknown { background: var(--border); color: var(--fg); }

.badge-success { background: var(--success); color: white; }
.badge-warning { background: var(--warning); color: black; }
.badge-error { background: var(--error); color: white; }
.badge-info { background: var(--accent); color: white; }

.summary-box {
  background: var(--code-bg);
  border-left: 4px solid var(--accent);
  padding: 1rem;
  margin-bottom: 1.5rem;
}

.evidence-card {
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 1rem;
  margin-bottom: 1rem;
}

.evidence-card h4 {
  margin-top: 0;
  color: var(--accent);
}

details {
  margin-bottom: 1rem;
}

summary {
  cursor: pointer;
  font-weight: 600;
  margin-bottom: 0.5rem;
}

.limitations {
  background: var(--code-bg);
  padding: 1rem;
  border-radius: 4px;
  font-size: 0.95rem;
}

a {
  color: var(--accent);
  text-decoration: none;
}

a:hover {
  text-decoration: underline;
}

.timestamp {
  font-family: "SF Mono", Monaco, monospace;
  font-size: 0.9em;
  color: var(--muted);
}
"""


def render_header(report: dict) -> str:
    """Render report header with investigation_id and generated_at."""
    inv_id = escape(report.get("investigation_id", "unknown"))
    generated = escape(report.get("generated_at", "unknown"))
    return f"""
<h1>Log Analysis Report</h1>
<table>
  <tr><th>Investigation ID</th><td><code>{inv_id}</code></td></tr>
  <tr><th>Generated</th><td><span class="timestamp">{generated}</span></td></tr>
</table>
"""


def render_summary(report: dict) -> str:
    """Render investigation summary section."""
    summary = report.get("summary", {})
    return f"""
<h2>Summary</h2>
<div class="summary-box">
  <p><strong>Symptom:</strong> {escape(summary.get("symptom", "N/A"))}</p>
  <p><strong>Impact:</strong> {escape(summary.get("impact", "N/A"))}</p>
  <p><strong>Conclusion:</strong> {escape(summary.get("conclusion", "N/A"))}</p>
</div>
"""


def render_root_cause(report: dict) -> str:
    """Render root cause section."""
    rc = report.get("root_cause", {})
    category = escape(rc.get("category", "unknown"))
    statement = escape(rc.get("statement", "N/A"))
    confidence = rc.get("confidence", "unknown")
    reason = escape(rc.get("confidence_reason", "N/A"))
    evidence_ids = rc.get("evidence_ids", [])

    evidence_links = ", ".join(f'<a href="#{escape(eid)}">{escape(eid)}</a>' for eid in evidence_ids)

    return f"""
<h2>Root Cause</h2>
<p><strong>Category:</strong> <span class="badge badge-info">{category}</span></p>
<p><strong>Statement:</strong> {statement}</p>
<p><strong>Confidence:</strong> <span class="badge badge-{confidence}">{confidence}</span></p>
<p><strong>Reason:</strong> {reason}</p>
<p><strong>Evidence:</strong> {evidence_links}</p>
"""


def render_timeline(report: dict) -> str:
    """Render timeline section."""
    timeline = report.get("timeline", [])
    if not timeline:
        return "<h2>Timeline</h2><p>No timeline entries.</p>"

    rows = []
    for entry in timeline:
        ts = escape(entry.get("timestamp", ""))
        service = escape(entry.get("service", ""))
        event = escape(entry.get("event", ""))
        log_id = escape(entry.get("log_id", ""))
        kind = escape(entry.get("event_kind", ""))
        rows.append(f"<tr><td class='timestamp'>{ts}</td><td>{service}</td><td>{event}</td><td><code>{log_id}</code></td><td>{kind}</td></tr>")

    table = f"""
<table>
  <thead>
    <tr><th>Timestamp</th><th>Service</th><th>Event</th><th>Log ID</th><th>Kind</th></tr>
  </thead>
  <tbody>
    {"".join(rows)}
  </tbody>
</table>
"""
    return f"<h2>Timeline</h2>{table}"


def render_causal_chain(report: dict) -> str:
    """Render causal chain section."""
    chain = report.get("causal_chain", [])
    if not chain:
        return "<h2>Causal Chain</h2><p>No causal chain.</p>"

    items = []
    for step in chain:
        desc = escape(step.get("description", ""))
        evidence_ids = step.get("evidence_ids", [])
        links = ", ".join(f'<a href="#{escape(eid)}">{escape(eid)}</a>' for eid in evidence_ids)
        items.append(f"<li>{desc}<br><small>Evidence: {links}</small></li>")

    return f"<h2>Causal Chain</h2><ol>{''.join(items)}</ol>"


def render_log_evidence(report: dict) -> str:
    """Render log evidence section."""
    evidence_list = report.get("log_evidence", [])
    if not evidence_list:
        return "<h2>Log Evidence</h2><p>No log evidence.</p>"

    cards = []
    for ev in evidence_list:
        eid = escape(ev.get("evidence_id", ""))
        log_id = escape(ev.get("log_id", ""))
        ts = escape(ev.get("timestamp", ""))
        service = escape(ev.get("service", ""))
        level = escape(ev.get("level", ""))
        error_code = escape(ev.get("error_code", ""))
        error_msg = escape(ev.get("error_message", ""))
        stack = escape(ev.get("stack_trace", ""))

        stack_html = ""
        if stack:
            stack_html = f"""
<details>
  <summary>Stack Trace</summary>
  <pre><code>{stack}</code></pre>
</details>
"""

        cards.append(f"""
<div class="evidence-card" id="{eid}">
  <h4>{eid}</h4>
  <table>
    <tr><th>Log ID</th><td><code>{log_id}</code></td></tr>
    <tr><th>Timestamp</th><td class="timestamp">{ts}</td></tr>
    <tr><th>Service</th><td>{service}</td></tr>
    <tr><th>Level</th><td>{level}</td></tr>
    <tr><th>Error Code</th><td><code>{error_code}</code></td></tr>
    <tr><th>Error Message</th><td>{error_msg}</td></tr>
  </table>
  {stack_html}
</div>
""")

    return f"<h2>Log Evidence</h2>{''.join(cards)}"


def render_database_checks(report: dict) -> str:
    """Render database checks section."""
    checks = report.get("database_checks", [])
    if not checks:
        return "<h2>Database Checks</h2><p>No database checks.</p>"

    cards = []
    for check in checks:
        eid = escape(check.get("evidence_id", ""))
        query_id = escape(check.get("query_id", ""))
        datasource = escape(check.get("datasource_id", ""))
        purpose = escape(check.get("purpose", ""))
        query = escape(check.get("query", ""))
        status = check.get("status", "unknown")
        row_count = escape(check.get("row_count", "N/A"))
        interpretation = escape(check.get("interpretation", "N/A"))

        cards.append(f"""
<div class="evidence-card" id="{eid}">
  <h4>{eid}</h4>
  <table>
    <tr><th>Query ID</th><td><code>{query_id}</code></td></tr>
    <tr><th>Datasource</th><td>{datasource}</td></tr>
    <tr><th>Purpose</th><td>{purpose}</td></tr>
    <tr><th>Query</th><td><code>{query}</code></td></tr>
    <tr><th>Status</th><td><span class="badge badge-{status}">{status}</span></td></tr>
    <tr><th>Row Count</th><td>{row_count}</td></tr>
    <tr><th>Interpretation</th><td>{interpretation}</td></tr>
  </table>
</div>
""")

    return f"<h2>Database Checks</h2>{''.join(cards)}"


def render_counter_evidence(report: dict) -> str:
    """Render counter evidence section."""
    counter = report.get("counter_evidence", [])
    if not counter:
        return "<h2>Counter Evidence</h2><p>No counter evidence.</p>"

    items = []
    for item in counter:
        title = escape(item.get("title", ""))
        desc = escape(item.get("description", ""))
        items.append(f"<li><strong>{title}:</strong> {desc}</li>")

    return f"<h2>Counter Evidence</h2><ul>{''.join(items)}</ul>"


def render_unresolved(report: dict) -> str:
    """Render unresolved questions section."""
    questions = report.get("unresolved_questions", [])
    if not questions:
        return "<h2>Unresolved Questions</h2><p>No unresolved questions.</p>"

    items = [f"<li>{escape(q)}</li>" for q in questions]
    return f"<h2>Unresolved Questions</h2><ul>{''.join(items)}</ul>"


def render_limitations(report: dict) -> str:
    """Render limitations section."""
    limits = report.get("limitations", {})
    items = []
    for key, value in limits.items():
        if isinstance(value, list):
            value = ", ".join(str(v) for v in value)
        items.append(f"<li><strong>{escape(key)}:</strong> {escape(value)}</li>")

    if not items:
        return "<h2>Limitations</h2><p>No limitations noted.</p>"

    return f"<h2>Limitations</h2><div class='limitations'><ul>{''.join(items)}</ul></div>"


def render_evidence_index(report: dict) -> str:
    """Render evidence index section."""
    index = report.get("evidence_index", [])
    if not index:
        return "<h2>Evidence Index</h2><p>No evidence.</p>"

    rows = []
    for ev in index:
        eid = escape(ev.get("evidence_id", ""))
        ev_type = escape(ev.get("type", ""))
        source = escape(ev.get("source", ""))
        summary = escape(ev.get("summary", ""))
        rows.append(f"<tr><td><a href='#{eid}'><code>{eid}</code></a></td><td>{ev_type}</td><td>{source}</td><td>{summary}</td></tr>")

    table = f"""
<table>
  <thead>
    <tr><th>Evidence ID</th><th>Type</th><th>Source</th><th>Summary</th></tr>
  </thead>
  <tbody>
    {"".join(rows)}
  </tbody>
</table>
"""
    return f"<h2>Evidence Index</h2>{table}"


def render_report(report: dict) -> str:
    """Render complete HTML report."""
    css = render_css()

    sections = [
        render_header(report),
        render_summary(report),
        render_root_cause(report),
        render_timeline(report),
        render_causal_chain(report),
        render_log_evidence(report),
        render_database_checks(report),
        render_counter_evidence(report),
        render_unresolved(report),
        render_limitations(report),
        render_evidence_index(report),
    ]

    html_content = "\n".join(sections)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'none';">
  <title>Log Analysis Report</title>
  <style>{css}</style>
</head>
<body>
{html_content}
</body>
</html>
"""


def main():
    """CLI entry point: render HTML from report-data.json."""
    import argparse

    parser = argparse.ArgumentParser(description="Render HTML report from report-data.json")
    parser.add_argument("input", help="Path to report-data.json")
    parser.add_argument("--output", "-o", help="Output HTML file (default: stdout)")
    args = parser.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        report = json.load(f)

    html_output = render_report(report)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(html_output)
        print(f"Report written to {args.output}")
    else:
        print(html_output)


if __name__ == "__main__":
    main()
