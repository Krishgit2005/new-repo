import os
import base64
import logging
from typing import Dict, Any, List, Optional
from jinja2 import Template
from analyzer.db import DatabaseManager

logger = logging.getLogger("analyzer.dashboard")

MAX_INLINE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Test Failure Analysis Report - Run {{ run.run_id[:8] }}</title>
    <!-- Chart.js for Developer Analytics -->
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
    <style>
        :root {
            /* Light Theme (Clean Developer Palette - Allure / Sentry Style) */
            --bg-page: #f8fafc;
            --bg-surface: #ffffff;
            --bg-subtle: #f1f5f9;
            --bg-code: #0f172a;
            --text-main: #0f172a;
            --text-muted: #64748b;
            --border-color: #e2e8f0;
            --border-dark: #cbd5e1;
            
            --status-pass: #16a34a;
            --status-pass-bg: #dcfce7;
            --status-fail: #dc2626;
            --status-fail-bg: #fee2e2;
            --status-flaky: #d97706;
            --status-flaky-bg: #fef3c7;
            --accent-brand: #2563eb;
            
            --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            --font-mono: "Fira Code", "Cascadia Code", Consolas, monospace;
        }

        [data-theme="dark"] {
            /* Dark Theme (Sentry / GitHub Dark Style) */
            --bg-page: #0d1117;
            --bg-surface: #161b22;
            --bg-subtle: #21262d;
            --bg-code: #010409;
            --text-main: #c9d1d9;
            --text-muted: #8b949e;
            --border-color: #30363d;
            --border-dark: #484f58;
            
            --status-pass: #3fb950;
            --status-pass-bg: rgba(46, 160, 67, 0.15);
            --status-fail: #f85149;
            --status-fail-bg: rgba(248, 81, 73, 0.15);
            --status-flaky: #d29922;
            --status-flaky-bg: rgba(210, 153, 34, 0.15);
            --accent-brand: #58a6ff;
        }

        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: var(--font-sans);
            background-color: var(--bg-page);
            color: var(--text-main);
            padding: 24px;
            font-size: 13px;
            line-height: 1.5;
        }

        .container {
            max-width: 1320px;
            margin: 0 auto;
        }

        /* Top Header Bar */
        .header-bar {
            background-color: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 16px 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 20px;
        }

        .header-left h1 {
            font-size: 1.25rem;
            font-weight: 700;
            color: var(--text-main);
            display: flex;
            align-items: center;
            gap: 10px;
        }

        .meta-line {
            display: flex;
            gap: 16px;
            margin-top: 6px;
            font-size: 0.8rem;
            color: var(--text-muted);
        }
        .meta-line code {
            font-family: var(--font-mono);
            color: var(--accent-brand);
        }

        .header-right {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .btn {
            background: var(--bg-subtle);
            color: var(--text-main);
            border: 1px solid var(--border-color);
            padding: 6px 12px;
            border-radius: 6px;
            font-size: 0.8rem;
            font-weight: 600;
            cursor: pointer;
            display: inline-flex;
            align-items: center;
            gap: 6px;
        }
        .btn:hover { border-color: var(--border-dark); }
        .btn-primary { background: var(--accent-brand); color: #fff; border: none; }

        /* KPI Metrics Grid */
        .kpi-row {
            display: grid;
            grid-template-columns: repeat(5, 1fr);
            gap: 12px;
            margin-bottom: 20px;
        }
        @media (max-width: 900px) { .kpi-row { grid-template-columns: repeat(2, 1fr); } }

        .kpi-card {
            background-color: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 14px 16px;
        }

        .kpi-title {
            font-size: 0.75rem;
            font-weight: 600;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }

        .kpi-value {
            font-size: 1.6rem;
            font-weight: 800;
            margin-top: 4px;
            line-height: 1;
        }

        /* Developer Visualizations Row */
        .analytics-row {
            display: grid;
            grid-template-columns: 340px 1fr;
            gap: 16px;
            margin-bottom: 20px;
        }
        @media (max-width: 900px) { .analytics-row { grid-template-columns: 1fr; } }

        .panel-card {
            background-color: var(--bg-surface);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 16px;
        }

        .panel-header {
            font-size: 0.9rem;
            font-weight: 700;
            margin-bottom: 12px;
            color: var(--text-main);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .chart-box {
            position: relative;
            height: 180px;
        }

        /* Tables */
        .dev-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 0.82rem;
        }
        .dev-table th {
            text-align: left;
            padding: 8px 12px;
            background-color: var(--bg-subtle);
            color: var(--text-muted);
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            border-bottom: 1px solid var(--border-color);
        }
        .dev-table td {
            padding: 10px 12px;
            border-bottom: 1px solid var(--border-color);
        }

        /* Status Pills */
        .pill {
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            display: inline-block;
        }
        .pill-pass { background: var(--status-pass-bg); color: var(--status-pass); }
        .pill-fail { background: var(--status-fail-bg); color: var(--status-fail); }
        .pill-flaky { background: var(--status-flaky-bg); color: var(--status-flaky); }

        /* Failure Clusters Accordion */
        .cluster-accordion {
            border: 1px solid var(--border-color);
            border-radius: 6px;
            margin-bottom: 8px;
            overflow: hidden;
        }

        .cluster-head {
            background: var(--bg-subtle);
            padding: 10px 14px;
            font-weight: 700;
            font-size: 0.85rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            cursor: pointer;
        }

        .cluster-body {
            padding: 12px;
            display: none;
            border-top: 1px solid var(--border-color);
        }

        /* Sentry-Style Master Detail Diagnostic Drawer */
        .master-detail-grid {
            display: grid;
            grid-template-columns: 280px 1fr;
            gap: 14px;
            min-height: 420px;
        }

        .failure-list {
            border: 1px solid var(--border-color);
            border-radius: 6px;
            background: var(--bg-subtle);
            max-height: 480px;
            overflow-y: auto;
        }

        .failure-item {
            padding: 10px 12px;
            border-bottom: 1px solid var(--border-color);
            cursor: pointer;
            transition: background 0.1s;
        }
        .failure-item:hover { background: var(--bg-surface); }
        .failure-item.active {
            background: var(--bg-surface);
            border-left: 3px solid var(--status-fail);
        }

        .item-nodeid {
            font-family: var(--font-mono);
            font-size: 0.8rem;
            font-weight: 700;
            color: var(--text-main);
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }

        .detail-pane {
            border: 1px solid var(--border-color);
            border-radius: 6px;
            padding: 16px;
            background: var(--bg-surface);
            max-height: 480px;
            overflow-y: auto;
        }

        .err-summary-box {
            background: var(--status-fail-bg);
            border-left: 3px solid var(--status-fail);
            padding: 10px 14px;
            font-weight: 600;
            color: var(--status-fail);
            font-size: 0.85rem;
            margin-bottom: 14px;
            border-radius: 0 4px 4px 0;
        }

        .tabs {
            display: flex;
            gap: 6px;
            border-bottom: 1px solid var(--border-color);
            margin-bottom: 12px;
            padding-bottom: 6px;
        }

        .tab-btn {
            background: transparent;
            border: none;
            color: var(--text-muted);
            padding: 4px 10px;
            font-size: 0.78rem;
            font-weight: 600;
            cursor: pointer;
            border-radius: 4px;
        }
        .tab-btn.active {
            background: var(--bg-subtle);
            color: var(--accent-brand);
        }

        .tab-content { display: none; }
        .tab-content.active { display: block; }

        pre {
            background: var(--bg-code);
            color: #f8fafc;
            border: 1px solid var(--border-color);
            border-radius: 6px;
            padding: 12px;
            font-family: var(--font-mono);
            font-size: 0.78rem;
            overflow-x: auto;
            white-space: pre-wrap;
            word-break: break-word;
        }

        .scr-img {
            max-width: 100%;
            max-height: 320px;
            border-radius: 6px;
            border: 1px solid var(--border-color);
            margin-top: 8px;
            cursor: zoom-in;
        }

        /* Modal Lightbox */
        .modal {
            display: none;
            position: fixed;
            z-index: 9999;
            left: 0; top: 0;
            width: 100%; height: 100%;
            background: rgba(0,0,0,0.85);
            justify-content: center;
            align-items: center;
        }
        .modal-img {
            max-width: 90%;
            max-height: 90%;
            border-radius: 6px;
            border: 1px solid var(--border-color);
        }

        .toast {
            position: fixed;
            bottom: 20px;
            right: 20px;
            background: var(--status-pass);
            color: #fff;
            padding: 8px 16px;
            border-radius: 6px;
            font-weight: 600;
            display: none;
            z-index: 10000;
        }
    </style>
</head>
<body>
    <div class="container">

        <!-- Header -->
        <header class="header-bar">
            <div class="header-left">
                <h1>
                    <span>🧪 Test Failure Analysis Report</span>
                </h1>
                <div class="meta-line">
                    <span>Run ID: <code>{{ run.run_id[:8] }}</code></span>
                    {% if run.git_branch %}<span>Branch: <code>{{ run.git_branch }}</code></span>{% endif %}
                    {% if run.git_sha %}<span>Commit: <code>{{ run.git_sha[:7] }}</code></span>{% endif %}
                    <span>Timestamp: {{ run.started_at[:19] }}</span>
                </div>
            </div>
            <div class="header-right">
                <button class="btn" onclick="toggleTheme()">Theme Toggle</button>
                <button class="btn btn-primary" onclick="window.print()">Print / Export</button>
            </div>
        </header>

        <!-- KPI Metrics -->
        <div class="kpi-row">
            <div class="kpi-card">
                <div class="kpi-title">Total Executed</div>
                <div class="kpi-value">{{ run.total_tests }}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Passed</div>
                <div class="kpi-value" style="color: var(--status-pass);">{{ run.total_passed }}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Failed / Error</div>
                <div class="kpi-value" style="color: var(--status-fail);">{{ run.total_failed }}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Flaky Flagged</div>
                <div class="kpi-value" style="color: var(--status-flaky);">{{ flaky_count }}</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-title">Error Clusters</div>
                <div class="kpi-value" style="color: var(--accent-brand);">{{ clusters|length }}</div>
            </div>
        </div>

        <!-- Visual Analytics Row -->
        <div class="analytics-row">
            <div class="panel-card">
                <div class="panel-header">Execution Distribution</div>
                <div class="chart-box">
                    <canvas id="distChart"></canvas>
                </div>
            </div>

            <div class="panel-card">
                <div class="panel-header">Failure Categories Breakdown</div>
                <div class="chart-box">
                    <canvas id="catChart"></canvas>
                </div>
            </div>
        </div>

        <!-- Flaky Tests Table -->
        {% if flaky_tests %}
        <div class="panel-card" style="margin-bottom: 20px;">
            <div class="panel-header">
                <span>⚡ Detected Flaky Tests (Score &ge; 20%)</span>
                <span class="pill pill-flaky">{{ flaky_count }} Flagged</span>
            </div>
            <table class="dev-table">
                <thead>
                    <tr>
                        <th>Test ID</th>
                        <th>Flakiness Score</th>
                        <th>Status Band</th>
                        <th>Flips / Window</th>
                        <th>Last Calculated</th>
                    </tr>
                </thead>
                <tbody>
                    {% for f in flaky_tests %}
                    <tr>
                        <td><code>{{ f.test_id }}</code></td>
                        <td><strong style="color: var(--status-flaky);">{{ f.flakiness_score }}%</strong></td>
                        <td><span class="pill pill-flaky">{{ f.status }}</span></td>
                        <td><strong>{{ f.flip_count }}</strong> / {{ f.window_size }}</td>
                        <td style="color: var(--text-muted);">{{ f.last_calculated_at[:19] }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>
        </div>
        {% endif %}

        <!-- Grouped Failure Clusters -->
        <div class="panel-card" style="margin-bottom: 20px;">
            <div class="panel-header">
                <span>📌 Grouped Error Clusters ({{ clusters|length }})</span>
            </div>
            {% for c in clusters %}
            <div class="cluster-accordion">
                <div class="cluster-head" onclick="toggleCluster('cl-{{ loop.index }}')">
                    <span>🏷️ {{ c.label }} <code style="font-size: 0.75rem; color: var(--text-muted);">({{ c.cluster_hash[:8] }})</code></span>
                    <span class="pill pill-fail">{{ c.run_occurrence_count }} failure(s)</span>
                </div>
                <div id="cl-{{ loop.index }}" class="cluster-body">
                    <pre>{{ c.example_trace }}</pre>
                </div>
            </div>
            {% endfor %}
        </div>

        <!-- Diagnostics Drawer -->
        <div class="panel-card">
            <div class="panel-header">
                <span>🔍 Failure Diagnostics Drawer</span>
            </div>
            <div class="master-detail-grid">
                <!-- Master List -->
                <div class="failure-list">
                    {% for r in failed_results %}
                    <div class="failure-item {% if loop.first %}active{% endif %}" onclick="selectFailure({{ loop.index0 }}, this)">
                        <div class="item-nodeid">{{ r.test_id.split('::')[-1] }}</div>
                        <div style="font-size: 0.75rem; color: var(--text-muted); margin-top: 2px;">{{ r.cluster_label or r.error_type }} • {{ r.duration_ms }}ms</div>
                    </div>
                    {% else %}
                    <div style="padding: 20px; color: var(--status-pass); text-align: center;">All Tests Passed</div>
                    {% endfor %}
                </div>

                <!-- Detail Pane -->
                <div class="detail-pane">
                    {% for r in failed_results %}
                    <div id="fail-det-{{ loop.index0 }}" class="fail-det-block" style="display: {% if loop.first %}block{% else %}none{% endif %};">
                        <div style="font-family: var(--font-mono); font-weight: 700; font-size: 0.85rem; margin-bottom: 6px;">
                            {{ r.test_id }}
                        </div>
                        <div style="display: flex; gap: 8px; margin-bottom: 10px;">
                            <span class="pill pill-fail">{{ r.cluster_label or 'FAILED' }}</span>
                            {% if r.flakiness_score and r.flakiness_score >= 20 %}
                            <span class="pill pill-flaky">Flaky: {{ r.flakiness_score }}%</span>
                            {% endif %}
                            <button class="btn" style="padding: 2px 8px; font-size: 0.75rem;" onclick="copyToClipboard(`{{ r.cluster_example_trace or r.error_message }}`)">📋 Copy Stack Trace</button>
                        </div>

                        <div class="err-summary-box">
                            {{ r.error_type }}: {{ r.error_message }}
                        </div>

                        <div class="tabs">
                            <button class="tab-btn active" onclick="showTab(this, 'tb-trace-{{ r.id }}')">Traceback</button>
                            {% if r.screenshot_data %}
                            <button class="tab-btn" onclick="showTab(this, 'tb-scr-{{ r.id }}')">📸 Screenshot</button>
                            {% endif %}
                            {% if r.stdout_data %}
                            <button class="tab-btn" onclick="showTab(this, 'tb-stdo-{{ r.id }}')">Stdout</button>
                            {% endif %}
                            {% if r.stderr_data %}
                            <button class="tab-btn" onclick="showTab(this, 'tb-stde-{{ r.id }}')">Stderr</button>
                            {% endif %}
                            {% if r.browser_log_data %}
                            <button class="tab-btn" onclick="showTab(this, 'tb-blog-{{ r.id }}')">Browser Logs</button>
                            {% endif %}
                        </div>

                        <div id="tb-trace-{{ r.id }}" class="tab-content active">
                            <pre>{{ r.cluster_example_trace or r.error_message }}</pre>
                        </div>

                        {% if r.screenshot_data %}
                        <div id="tb-scr-{{ r.id }}" class="tab-content">
                            <img src="{{ r.screenshot_data }}" class="scr-img" onclick="openModal(this.src)" alt="Failure Screenshot">
                        </div>
                        {% endif %}

                        {% if r.stdout_data %}
                        <div id="tb-stdo-{{ r.id }}" class="tab-content">
                            <pre>{{ r.stdout_data }}</pre>
                        </div>
                        {% endif %}

                        {% if r.stderr_data %}
                        <div id="tb-stde-{{ r.id }}" class="tab-content">
                            <pre>{{ r.stderr_data }}</pre>
                        </div>
                        {% endif %}

                        {% if r.browser_log_data %}
                        <div id="tb-blog-{{ r.id }}" class="tab-content">
                            <pre>{{ r.browser_log_data }}</pre>
                        </div>
                        {% endif %}
                    </div>
                    {% endfor %}
                </div>
            </div>
        </div>

    </div>

    <!-- Modal Lightbox -->
    <div id="imageModal" class="modal" onclick="closeModal()">
        <img id="modalImg" class="modal-img">
    </div>

    <div id="toast" class="toast">Copied to Clipboard!</div>

    <script>
        function toggleTheme() {
            const html = document.documentElement;
            const current = html.getAttribute("data-theme");
            html.setAttribute("data-theme", current === "dark" ? "light" : "dark");
        }

        function selectFailure(idx, elem) {
            document.querySelectorAll(".failure-item").forEach(i => i.classList.remove("active"));
            elem.classList.add("active");

            document.querySelectorAll(".fail-det-block").forEach(b => b.style.display = "none");
            const target = document.getElementById("fail-det-" + idx);
            if (target) target.style.display = "block";
        }

        function showTab(btn, tabId) {
            const block = btn.closest(".fail-det-block");
            block.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
            block.querySelectorAll(".tab-content").forEach(c => c.classList.remove("active"));
            btn.classList.add("active");
            block.querySelector("#" + tabId).classList.add("active");
        }

        function toggleCluster(id) {
            const elem = document.getElementById(id);
            elem.style.display = elem.style.display === "block" ? "none" : "block";
        }

        function openModal(src) {
            document.getElementById("modalImg").src = src;
            document.getElementById("imageModal").style.display = "flex";
        }

        function closeModal() {
            document.getElementById("imageModal").style.display = "none";
        }

        function copyToClipboard(text) {
            navigator.clipboard.writeText(text).then(() => {
                const toast = document.getElementById("toast");
                toast.style.display = "block";
                setTimeout(() => { toast.style.display = "none"; }, 2000);
            });
        }

        document.addEventListener("DOMContentLoaded", function() {
            const distCtx = document.getElementById('distChart').getContext('2d');
            new Chart(distCtx, {
                type: 'doughnut',
                data: {
                    labels: ['Passed', 'Failed', 'Flaky'],
                    datasets: [{
                        data: [{{ run.total_passed }}, {{ run.total_failed }}, {{ flaky_count }}],
                        backgroundColor: ['#16a34a', '#dc2626', '#d97706'],
                        borderWidth: 0
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { position: 'right', labels: { color: '#8b949e', font: { size: 11 } } } }
                }
            });

            const catCtx = document.getElementById('catChart').getContext('2d');
            new Chart(catCtx, {
                type: 'bar',
                data: {
                    labels: [{% for c in clusters %}"{{ c.label }}",{% endfor %}],
                    datasets: [{
                        label: 'Failures',
                        data: [{% for c in clusters %}{{ c.run_occurrence_count }},{% endfor %}],
                        backgroundColor: '#2563eb',
                        borderRadius: 4
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: { legend: { display: false } },
                    scales: {
                        x: { ticks: { color: '#8b949e' }, grid: { display: false } },
                        y: { ticks: { color: '#8b949e' }, grid: { color: 'rgba(255,255,255,0.05)' } }
                    }
                }
            });
        });
    </script>
</body>
</html>
"""

def generate_dashboard(db_path: str = "./.analyzer/analyzer.db", run_id: Optional[str] = None,
                       output_path: str = "reports/failure_dashboard.html",
                       inline_assets: bool = True) -> str:
    db = DatabaseManager(db_path)
    if not run_id:
        run_id = db.get_latest_run_id()

    if not run_id:
        raise ValueError("No test runs found in database to generate report.")

    run = db.get_run(run_id)
    results = db.get_run_results(run_id)
    clusters = db.get_error_clusters_summary(run_id)
    flaky_tests = db.get_flaky_metrics_all(threshold=20)

    failed_results = [r for r in results if r["outcome"] in ("failed", "error")]

    total_inlined_bytes = 0
    warning_msg = None

    # Load artifacts into results dictionary
    for r in failed_results:
        # Screenshot
        scr_path = r.get("screenshot_path")
        if scr_path and os.path.exists(scr_path):
            file_size = os.path.getsize(scr_path)
            total_inlined_bytes += file_size
            if inline_assets:
                with open(scr_path, "rb") as f:
                    encoded = base64.b64encode(f.read()).decode("utf-8")
                    r["screenshot_data"] = f"data:image/png;base64,{encoded}"
            else:
                rel_path = os.path.relpath(scr_path, os.path.dirname(output_path))
                r["screenshot_data"] = rel_path

        # Stdout
        stdo_path = r.get("stdout_path")
        if stdo_path and os.path.exists(stdo_path):
            with open(stdo_path, "r", encoding="utf-8", errors="ignore") as f:
                r["stdout_data"] = f.read()

        # Stderr
        stde_path = r.get("stderr_path")
        if stde_path and os.path.exists(stde_path):
            with open(stde_path, "r", encoding="utf-8", errors="ignore") as f:
                r["stderr_data"] = f.read()

        # Browser logs
        blog_path = r.get("browser_log_path")
        if blog_path and os.path.exists(blog_path):
            with open(blog_path, "r", encoding="utf-8", errors="ignore") as f:
                r["browser_log_data"] = f.read()

    if total_inlined_bytes > MAX_INLINE_SIZE_BYTES:
        mb_size = total_inlined_bytes / (1024 * 1024)
        warning_msg = f"Total inlined asset size is {mb_size:.1f} MB (exceeds 20MB limit). Consider passing `--no-inline-assets`."
        logger.warning(warning_msg)

    template = Template(HTML_TEMPLATE)
    html_out = template.render(
        run=run,
        clusters=clusters,
        flaky_tests=flaky_tests,
        flaky_count=len(flaky_tests),
        failed_results=failed_results,
        window_size=20,
        warning_msg=warning_msg
    )

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_out)

    return output_path
