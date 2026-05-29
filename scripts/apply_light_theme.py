"""Apply light theme tokens and nav/toast/chart overrides to styles.css."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "static" / "styles.css"
text = ROOT.read_text(encoding="utf-8")

start = text.index(":root {")
end = text.index("\n* {", start)

new_root = """:root {
  --font: "Times New Roman", Times, serif;
  --font-mono: "Times New Roman", Times, serif;
  --bg: #f3f6fa;
  --bg-elevated: #ffffff;
  --bg-card: #ffffff;
  --bg-hover: #eef2f7;
  --bg-input: #ffffff;
  --accent: #0e8ab8;
  --accent-bright: #0ea5d4;
  --accent-mid: #0a6f94;
  --accent-soft: rgba(14, 138, 184, 0.1);
  --accent-glow: rgba(14, 138, 184, 0.22);
  --green: #0d9488;
  --green-mid: #14b8a6;
  --green-soft: rgba(20, 184, 166, 0.1);
  --gold: #b45309;
  --gold-soft: rgba(180, 83, 9, 0.1);
  --border: #d5dde8;
  --border-subtle: #e8edf3;
  --muted: #64748b;
  --text: #1e293b;
  --text-strong: #0f172a;
  --text-dim: #94a3b8;
  --text-muted: #64748b;
  --red: #dc2626;
  --blue: #2563eb;
  --blue-soft: rgba(37, 99, 235, 0.1);
  --table-header-bg: linear-gradient(180deg, #eef2f7 0%, #e3e9f1 100%);
  --table-row: #ffffff;
  --table-row-alt: #f8fafc;
  --table-row-hover: #f1f5f9;
  --table-row-qual: rgba(20, 184, 166, 0.08);
  --pill-danger-bg: rgba(220, 38, 38, 0.08);
  --pill-danger-border: rgba(220, 38, 38, 0.28);
  --pill-success-bg: rgba(20, 184, 166, 0.1);
  --pill-success-border: rgba(20, 184, 166, 0.32);
  --shadow: 0 8px 32px rgba(15, 23, 42, 0.08);
  --shadow-sm: 0 2px 12px rgba(15, 23, 42, 0.06);
  --nav-h: 4.5rem;
  --radius: 16px;
  --radius-sm: 10px;
  --on-accent: #ffffff;
  --nav-shine: rgba(255, 255, 255, 0.85);
  --nav-glass: rgba(14, 138, 184, 0.08);
  --nav-glass-border: rgba(14, 138, 184, 0.22);
  --nav-text: #334155;
  --nav-text-muted: #64748b;
  --nav-text-strong: #0f172a;
  --overlay: rgba(15, 23, 42, 0.42);
  --chart-tooltip-bg: rgba(255, 255, 255, 0.98);
  --chart-grid-stroke: rgba(15, 23, 42, 0.08);
  color-scheme: light;
}
"""

text = text[:start] + new_root + text[end:]

replacements = [
    (
        "  background:\n    radial-gradient(ellipse 120% 80% at 0% -20%, rgba(94, 196, 232, 0.08), transparent 50%),\n    radial-gradient(ellipse 90% 60% at 100% 0%, rgba(94, 234, 212, 0.05), transparent 45%),\n    var(--bg);",
        "  background:\n    radial-gradient(ellipse 120% 80% at 0% -20%, rgba(14, 165, 212, 0.08), transparent 50%),\n    radial-gradient(ellipse 90% 60% at 100% 0%, rgba(20, 184, 166, 0.06), transparent 45%),\n    var(--bg);",
    ),
    (
        """.top-nav {
  --nav-shine: rgba(255, 255, 255, 0.16);
  --nav-glass: rgba(255, 255, 255, 0.1);
  --nav-glass-border: rgba(255, 255, 255, 0.22);
  position: sticky;
  top: 0;
  z-index: 100;
  background:
    linear-gradient(
      180deg,
      #1e2636 0%,
      #171d2a 42%,
      #12161f 78%,
      #0d1018 100%
    );
  border-bottom: 1px solid rgba(94, 196, 232, 0.18);
  box-shadow:
    0 6px 32px rgba(0, 0, 0, 0.55),
    inset 0 1px 0 var(--nav-shine);
  backdrop-filter: blur(14px);
  overflow: hidden;
}""",
        """.top-nav {
  position: sticky;
  top: 0;
  z-index: 100;
  background:
    linear-gradient(
      180deg,
      #ffffff 0%,
      #f8fafc 55%,
      #f1f5f9 100%
    );
  border-bottom: 1px solid rgba(14, 138, 184, 0.16);
  box-shadow:
    0 4px 24px rgba(15, 23, 42, 0.07),
    inset 0 1px 0 var(--nav-shine);
  backdrop-filter: blur(14px);
  overflow: hidden;
}""",
    ),
    (
        """.top-nav::after {
  content: "";
  position: absolute;
  inset: 0;
  background: linear-gradient(
    105deg,
    transparent 38%,
    rgba(255, 255, 255, 0.07) 50%,
    transparent 62%
  );
  pointer-events: none;
}""",
        """.top-nav::after {
  content: "";
  position: absolute;
  inset: 0;
  background: linear-gradient(
    105deg,
    transparent 38%,
    rgba(14, 165, 212, 0.06) 50%,
    transparent 62%
  );
  pointer-events: none;
}""",
    ),
    (".brand {\n  display: flex;\n  align-items: center;\n  gap: 0.7rem;\n  text-decoration: none;\n  color: #fff;", ".brand {\n  display: flex;\n  align-items: center;\n  gap: 0.7rem;\n  text-decoration: none;\n  color: var(--nav-text-strong);"),
    (".brand-text small {\n  font-size: 0.68rem;\n  color: rgba(255, 255, 255, 0.72);", ".brand-text small {\n  font-size: 0.68rem;\n  color: var(--nav-text-muted);"),
    (".brand-text strong {\n  font-size: 1.02rem;\n  font-weight: 700;\n  letter-spacing: 0.02em;\n  text-shadow: 0 1px 8px rgba(0, 0, 0, 0.25);\n}", ".brand-text strong {\n  font-size: 1.02rem;\n  font-weight: 700;\n  letter-spacing: 0.02em;\n}"),
    (".nav-link {\n  padding: 0.42rem 0.95rem;\n  border-radius: 999px;\n  color: rgba(255, 255, 255, 0.78);", ".nav-link {\n  padding: 0.42rem 0.95rem;\n  border-radius: 999px;\n  color: var(--nav-text);"),
    (".nav-link:hover {\n  color: #fff;", ".nav-link:hover {\n  color: var(--nav-text-strong);"),
    (".nav-link.active {\n  color: #fff;\n  border-color: rgba(94, 196, 232, 0.55);\n  background: rgba(94, 196, 232, 0.14);\n  box-shadow:\n    0 0 0 1px rgba(94, 196, 232, 0.25),\n    0 4px 16px rgba(0, 0, 0, 0.25),\n    0 0 14px rgba(94, 196, 232, 0.2),\n    inset 0 1px 0 rgba(255, 255, 255, 0.15);", ".nav-link.active {\n  color: var(--accent-mid);\n  border-color: rgba(14, 138, 184, 0.35);\n  background: var(--accent-soft);\n  box-shadow:\n    0 0 0 1px rgba(14, 138, 184, 0.12),\n    0 4px 14px rgba(14, 138, 184, 0.12),\n    inset 0 1px 0 rgba(255, 255, 255, 0.9);"),
    (
        """.nav-reg-alert {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.2rem 0.55rem 0.2rem 0.65rem;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(0, 0, 0, 0.14);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
}""",
        """.nav-reg-alert {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.2rem 0.55rem 0.2rem 0.65rem;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--bg-hover);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.9);
}""",
    ),
    (".nav-reg-alert-label {\n  font-size: 0.58rem;\n  text-transform: uppercase;\n  letter-spacing: 0.07em;\n  color: rgba(255, 255, 255, 0.62);", ".nav-reg-alert-label {\n  font-size: 0.58rem;\n  text-transform: uppercase;\n  letter-spacing: 0.07em;\n  color: var(--nav-text-muted);"),
    (
        """.nav-reg-alert-input {
  width: 4.25rem;
  padding: 0.18rem 0.35rem;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.22);
  background: rgba(255, 255, 255, 0.1);
  color: #fff;""",
        """.nav-reg-alert-input {
  width: 4.25rem;
  padding: 0.18rem 0.35rem;
  border-radius: 6px;
  border: 1px solid var(--border);
  background: var(--bg-elevated);
  color: var(--text-strong);""",
    ),
    (".nav-reg-alert-input::placeholder {\n  color: rgba(255, 255, 255, 0.35);", ".nav-reg-alert-input::placeholder {\n  color: var(--text-dim);"),
    (".nav-reg-alert-suffix {\n  font-size: 0.78rem;\n  font-weight: 700;\n  color: rgba(255, 255, 255, 0.72);", ".nav-reg-alert-suffix {\n  font-size: 0.78rem;\n  font-weight: 700;\n  color: var(--nav-text);"),
    (
        """.toast {
  pointer-events: auto;
  display: flex;
  align-items: flex-start;
  gap: 0.65rem;
  padding: 0.85rem 0.95rem;
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  background: rgba(18, 24, 38, 0.96);
  color: #fff;
  box-shadow:
    0 12px 32px rgba(0, 0, 0, 0.45),
    0 0 0 1px rgba(255, 255, 255, 0.06);""",
        """.toast {
  pointer-events: auto;
  display: flex;
  align-items: flex-start;
  gap: 0.65rem;
  padding: 0.85rem 0.95rem;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: var(--bg-elevated);
  color: var(--text-strong);
  box-shadow: var(--shadow);""",
    ),
    (
        """.toast--warning {
  border-color: rgba(255, 196, 94, 0.55);
  background: linear-gradient(
    135deg,
    rgba(42, 32, 12, 0.98) 0%,
    rgba(24, 20, 14, 0.98) 100%
  );
}""",
        """.toast--warning {
  border-color: rgba(180, 83, 9, 0.35);
  background: linear-gradient(
    135deg,
    #fffbeb 0%,
    #fef3c7 100%
  );
}""",
    ),
    (".toast-message {\n  font-size: 0.78rem;\n  line-height: 1.35;\n  color: rgba(255, 255, 255, 0.78);", ".toast-message {\n  font-size: 0.78rem;\n  line-height: 1.35;\n  color: var(--text-muted);"),
    (".toast-close {\n  flex: 0 0 auto;\n  border: none;\n  background: transparent;\n  color: rgba(255, 255, 255, 0.55);", ".toast-close {\n  flex: 0 0 auto;\n  border: none;\n  background: transparent;\n  color: var(--text-dim);"),
    (".toast-close:hover {\n  color: #fff;", ".toast-close:hover {\n  color: var(--text-strong);"),
    (
        """.nav-metrics-wrap {
  display: flex;
  align-items: center;
  gap: 0.2rem;
  padding: 0.15rem 0.35rem;
  border-radius: 999px;
  background: rgba(0, 0, 0, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.1);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.08);
}""",
        """.nav-metrics-wrap {
  display: flex;
  align-items: center;
  gap: 0.2rem;
  padding: 0.15rem 0.35rem;
  border-radius: 999px;
  background: var(--bg-hover);
  border: 1px solid var(--border);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.9);
}""",
    ),
    (
        """.nav-metric-nav-btn {
  flex: 0 0 auto;
  width: 1.55rem;
  height: 1.55rem;
  padding: 0;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.25);
  background: rgba(255, 255, 255, 0.08);
  color: rgba(255, 255, 255, 0.9);""",
        """.nav-metric-nav-btn {
  flex: 0 0 auto;
  width: 1.55rem;
  height: 1.55rem;
  padding: 0;
  border-radius: 50%;
  border: 1px solid var(--border);
  background: var(--bg-elevated);
  color: var(--nav-text);""",
    ),
    (".nav-metric-nav-btn:hover {\n  border-color: rgba(94, 196, 232, 0.6);\n  background: rgba(255, 255, 255, 0.18);", ".nav-metric-nav-btn:hover {\n  border-color: rgba(14, 138, 184, 0.45);\n  background: var(--accent-soft);"),
    (
        """.nav-metric {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 0.04rem;
  padding: 0.28rem 0.7rem;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.18);
  background: rgba(255, 255, 255, 0.08);
  text-decoration: none;
  color: #fff;""",
        """.nav-metric {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 0.04rem;
  padding: 0.28rem 0.7rem;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--bg-elevated);
  text-decoration: none;
  color: var(--nav-text-strong);""",
    ),
    (".nav-metric:hover {\n  border-color: rgba(255, 255, 255, 0.38);\n  background: rgba(255, 255, 255, 0.14);\n  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.18);", ".nav-metric:hover {\n  border-color: rgba(14, 138, 184, 0.35);\n  background: var(--accent-soft);\n  box-shadow: var(--shadow-sm);"),
    (".nav-metric-label {\n  font-size: 0.58rem;\n  text-transform: uppercase;\n  letter-spacing: 0.07em;\n  color: rgba(255, 255, 255, 0.62);", ".nav-metric-label {\n  font-size: 0.58rem;\n  text-transform: uppercase;\n  letter-spacing: 0.07em;\n  color: var(--nav-text-muted);"),
    (".nav-metric-val {\n  font-size: 0.86rem;\n  font-weight: 700;\n  font-variant-numeric: tabular-nums;\n  text-shadow: 0 1px 4px rgba(0, 0, 0, 0.2);\n}", ".nav-metric-val {\n  font-size: 0.86rem;\n  font-weight: 700;\n  font-variant-numeric: tabular-nums;\n}"),
    (".modal-backdrop {\n  position: absolute;\n  inset: 0;\n  background: rgba(0, 0, 0, 0.65);\n}", ".modal-backdrop {\n  position: absolute;\n  inset: 0;\n  background: var(--overlay);\n}"),
    (".modal-panel {\n  position: relative;\n  width: min(1200px, 100%);\n  max-height: calc(100vh - 2.5rem);\n  background: var(--bg-card);\n  border: 1px solid var(--border);\n  border-radius: var(--radius);\n  box-shadow: 0 24px 64px rgba(0, 0, 0, 0.55);", ".modal-panel {\n  position: relative;\n  width: min(1200px, 100%);\n  max-height: calc(100vh - 2.5rem);\n  background: var(--bg-card);\n  border: 1px solid var(--border);\n  border-radius: var(--radius);\n  box-shadow: var(--shadow);"),
    (
        """.metric-chart-tooltip {
  position: absolute;
  z-index: 5;
  pointer-events: none;
  padding: 0.4rem 0.65rem;
  border-radius: 8px;
  border: 1px solid rgba(94, 196, 232, 0.45);
  background: rgba(14, 18, 26, 0.94);
  color: var(--text-strong);
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.35;
  white-space: nowrap;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.45);""",
        """.metric-chart-tooltip {
  position: absolute;
  z-index: 5;
  pointer-events: none;
  padding: 0.4rem 0.65rem;
  border-radius: 8px;
  border: 1px solid rgba(14, 138, 184, 0.35);
  background: var(--chart-tooltip-bg);
  color: var(--text-strong);
  font-size: 0.78rem;
  font-weight: 600;
  line-height: 1.35;
  white-space: nowrap;
  box-shadow: var(--shadow-sm);""",
    ),
    (".metric-chart-hover-dot {\n  fill: var(--accent);\n  stroke: #fff;", ".metric-chart-hover-dot {\n  fill: var(--accent);\n  stroke: var(--bg-elevated);"),
    (".metric-chart-grid {\n  stroke: rgba(255, 255, 255, 0.06);", ".metric-chart-grid {\n  stroke: var(--chart-grid-stroke);"),
    (".metric-chart-empty {\n  position: absolute;\n  inset: 0;\n  display: flex;\n  align-items: center;\n  justify-content: center;\n  padding: 1rem;\n  text-align: center;\n  font-size: 0.9rem;\n  color: var(--muted);\n  background: rgba(10, 13, 18, 0.85);\n}", ".metric-chart-empty {\n  position: absolute;\n  inset: 0;\n  display: flex;\n  align-items: center;\n  justify-content: center;\n  padding: 1rem;\n  text-align: center;\n  font-size: 0.9rem;\n  color: var(--muted);\n  background: rgba(255, 255, 255, 0.82);\n}"),
    (".btn-accent {\n  background: linear-gradient(180deg, var(--accent-mid) 0%, #2a7a9e 100%);\n  color: #fff;", ".btn-accent {\n  background: linear-gradient(180deg, var(--accent-mid) 0%, #087196 100%);\n  color: var(--on-accent);"),
    (".btn-accent:hover {\n  background: linear-gradient(180deg, var(--accent) 0%, var(--accent-mid) 100%);\n  border-color: var(--accent);\n  color: #fff;", ".btn-accent:hover {\n  background: linear-gradient(180deg, var(--accent) 0%, var(--accent-mid) 100%);\n  border-color: var(--accent);\n  color: var(--on-accent);"),
    (
        """.my-miners-toolbar {
  --toolbar-font: "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, "Helvetica Neue", sans-serif;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: stretch;
  gap: 0.75rem;
  margin-bottom: 1.15rem;
  padding: 0.75rem;
  width: 100%;
  border-radius: 20px;
  background:
    linear-gradient(145deg, rgba(22, 27, 38, 0.92) 0%, rgba(12, 15, 22, 0.96) 100%);
  border: 1px solid rgba(94, 196, 232, 0.14);
  box-shadow:
    0 8px 32px rgba(0, 0, 0, 0.38),
    inset 0 1px 0 rgba(255, 255, 255, 0.06);""",
        """.my-miners-toolbar {
  --toolbar-font: "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, "Helvetica Neue", sans-serif;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: stretch;
  gap: 0.75rem;
  margin-bottom: 1.15rem;
  padding: 0.75rem;
  width: 100%;
  border-radius: 20px;
  background:
    linear-gradient(145deg, #ffffff 0%, #f8fafc 100%);
  border: 1px solid var(--border);
  box-shadow: var(--shadow-sm);""",
    ),
    (
        """.my-miners-toolbar-dereg {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 0.55rem;
  min-width: 7.5rem;
  max-width: 11rem;
  padding: 0.7rem 0.85rem;
  border-radius: 14px;
  background: rgba(0, 0, 0, 0.28);
  border: 1px solid rgba(255, 255, 255, 0.06);
}""",
        """.my-miners-toolbar-dereg {
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: 0.55rem;
  min-width: 7.5rem;
  max-width: 11rem;
  padding: 0.7rem 0.85rem;
  border-radius: 14px;
  background: var(--bg-hover);
  border: 1px solid var(--border-subtle);
}""",
    ),
    (".dereg-strip-label {\n  font-size: 0.62rem;\n  font-weight: 700;\n  text-transform: uppercase;\n  letter-spacing: 0.14em;\n  color: rgba(255, 255, 255, 0.45);", ".dereg-strip-label {\n  font-size: 0.62rem;\n  font-weight: 700;\n  text-transform: uppercase;\n  letter-spacing: 0.14em;\n  color: var(--text-dim);"),
    (
        """.wallet-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  min-width: 0;
  min-height: 7.25rem;
  padding: 0.8rem 0.95rem;
  border-radius: 16px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  background:
    linear-gradient(165deg, rgba(24, 30, 44, 0.95) 0%, rgba(13, 17, 25, 0.98) 100%);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.08),
    0 4px 16px rgba(0, 0, 0, 0.28);""",
        """.wallet-card {
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  min-width: 0;
  min-height: 7.25rem;
  padding: 0.8rem 0.95rem;
  border-radius: 16px;
  border: 1px solid var(--border);
  background:
    linear-gradient(165deg, #ffffff 0%, #f8fafc 100%);
  box-shadow: var(--shadow-sm);""",
    ),
    (
        """.wallet-card-balance {
  padding-left: 1.1rem;
  border-color: rgba(94, 196, 232, 0.18);
  background:
    linear-gradient(165deg, rgba(26, 34, 50, 0.98) 0%, rgba(14, 18, 28, 0.99) 100%);
}""",
        """.wallet-card-balance {
  padding-left: 1.1rem;
  border-color: rgba(14, 138, 184, 0.22);
  background:
    linear-gradient(165deg, #ffffff 0%, #f0f9ff 100%);
}""",
    ),
    (".wallet-card-title {\n  font-size: 0.58rem;\n  font-weight: 700;\n  text-transform: uppercase;\n  letter-spacing: 0.14em;\n  color: rgba(255, 255, 255, 0.42);", ".wallet-card-title {\n  font-size: 0.58rem;\n  font-weight: 700;\n  text-transform: uppercase;\n  letter-spacing: 0.14em;\n  color: var(--text-dim);"),
    (".wallet-usd {\n  font-size: 0.74rem;\n  color: rgba(255, 255, 255, 0.52);", ".wallet-usd {\n  font-size: 0.74rem;\n  color: var(--text-muted);"),
    (".wallet-usd--balance {\n  font-size: 0.8rem;\n  color: rgba(255, 255, 255, 0.58);", ".wallet-usd--balance {\n  font-size: 0.8rem;\n  color: var(--text-muted);"),
    (".wallet-delegated {\n  margin-top: auto;\n  padding-top: 0.55rem;\n  border-top: 1px solid rgba(255, 255, 255, 0.07);\n  font-size: 0.58rem;\n  color: rgba(255, 255, 255, 0.36);", ".wallet-delegated {\n  margin-top: auto;\n  padding-top: 0.55rem;\n  border-top: 1px solid var(--border-subtle);\n  font-size: 0.58rem;\n  color: var(--text-dim);"),
    (".wallet-breakdown-label {\n  color: rgba(255, 255, 255, 0.5);", ".wallet-breakdown-label {\n  color: var(--text-muted);"),
    (".wallet-breakdown-val {\n  font-weight: 700;\n  font-variant-numeric: tabular-nums;\n  color: rgba(255, 255, 255, 0.94);", ".wallet-breakdown-val {\n  font-weight: 700;\n  font-variant-numeric: tabular-nums;\n  color: var(--text-strong);"),
    (".wallet-breakdown-bar {\n  display: flex;\n  height: 0.32rem;\n  margin-top: 0.45rem;\n  border-radius: 999px;\n  overflow: hidden;\n  background: rgba(255, 255, 255, 0.07);\n}", ".wallet-breakdown-bar {\n  display: flex;\n  height: 0.32rem;\n  margin-top: 0.45rem;\n  border-radius: 999px;\n  overflow: hidden;\n  background: var(--border-subtle);"),
    (".miner-uid-link--last {\n  color: rgba(255, 255, 255, 0.72);", ".miner-uid-link--last {\n  color: var(--text-muted);"),
    (
        """.stat-hero {
  background: linear-gradient(135deg, var(--accent-mid) 0%, #2a5a78 100%);
  color: #fff;
  border: none;
}

.stat-hero label {
  color: rgba(255, 255, 255, 0.75);
}

.stat-hero .val {
  color: #fff;
}

.stat-hero .sub {
  color: rgba(255, 255, 255, 0.8);
}""",
        """.stat-hero {
  background: linear-gradient(135deg, var(--accent-mid) 0%, #087196 100%);
  color: var(--on-accent);
  border: none;
}

.stat-hero label {
  color: rgba(255, 255, 255, 0.85);
}

.stat-hero .val {
  color: var(--on-accent);
}

.stat-hero .sub {
  color: rgba(255, 255, 255, 0.9);
}""",
    ),
]

for old, new in replacements:
    if old not in text:
        raise SystemExit(f"Missing block:\n{old[:120]}...")
    text = text.replace(old, new, 1)

# Remaining nav status / qual stat buttons - read and patch
more = [
    (
        """.top-nav .my-qual-stat,
.top-nav .my-reg-stat {
  padding: 0.28rem 0.75rem;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.22);
  background: rgba(255, 255, 255, 0.1);""",
        """.top-nav .my-qual-stat,
.top-nav .my-reg-stat {
  padding: 0.28rem 0.75rem;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--bg-elevated);""",
    ),
]
for old, new in more:
    if old in text:
        text = text.replace(old, new, 1)

ROOT.write_text(text, encoding="utf-8")
print("light theme applied")
