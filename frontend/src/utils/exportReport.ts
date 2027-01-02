import type { A2UIComponent, PatchProposal, PersonaOption, RunSummary } from "../types";
import { describeOpenFindings } from "./openFindings";

function escHtml(val: unknown): string {
  return String(val ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

/** Split collapsed single-line unified diffs back into readable multi-line output. */
export function formatReadableDiff(raw: string): string {
  const s = (raw ?? "").trim();
  if (!s || s.includes("\n")) return raw ?? "";
  if (!s.includes("+++ ") && !s.includes("@@ ")) return raw;

  let out = s
    .replace(/\s+(\+\+\+\s+)/g, "\n$1")
    .replace(/\s+(@@\s+-\d+(?:,\d+)?\s+\+\d+(?:,\d+)?\s+@@)\s*/g, "\n$1\n");

  const lines = out.split("\n");
  const result: string[] = [];
  let inHunk = false;
  for (const line of lines) {
    if (/^@@\s+-\d+(?:,\d+)?\s+\+\d+(?:,\d+)?\s+@@/.test(line)) {
      inHunk = true;
      result.push(line);
      continue;
    }
    if (line.startsWith("--- ") || line.startsWith("+++ ")) {
      inHunk = false;
      result.push(line);
      continue;
    }
    if (inHunk) {
      // Split single-line hunk bodies before + / - diff lines following rule/statement endings
      const split = line.replace(/([};>"'*/)])\s+(?=[+-](?=[^\s]))/g, "$1\n");
      result.push(split);
    } else {
      result.push(line);
    }
  }
  return result.join("\n").trim();
}

/** Insert line breaks after closing braces in minified single-line CSS patches. */
export function formatReadableCss(raw: string): string {
  const s = (raw ?? "").trim();
  if (!s || s.includes("\n") || !s.includes("}")) return raw ?? "";

  let out = "";
  let quote: string | null = null;
  let escaped = false;
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    out += ch;
    if (escaped) {
      escaped = false;
      continue;
    }
    if (quote) {
      if (ch === "\\") escaped = true;
      else if (ch === quote) quote = null;
      continue;
    }
    if (ch === '"' || ch === "'") {
      quote = ch;
    } else if (ch === "}" && i < s.length - 1) {
      let j = i + 1;
      while (j < s.length && s[j] === " ") j++;
      if (j < s.length && s[j] !== "\n") {
        out += "\n";
        i = j - 1;
      }
    }
  }
  return out;
}

interface ReportPayload {
  targetUrl: string;
  goal: string;
  persona: PersonaOption | null;
  summary: RunSummary | null;
  patch: PatchProposal | null;
  components: A2UIComponent[];
  beforeWipeSrc: string | null;
  afterWipeSrc: string | null;
}

function inferWcagLevel(criterion: string): "A" | "AA" | "AAA" {
  const c = criterion || "";
  if (/\bAAA\b/i.test(c)) return "AAA";
  if (/\bAA\b/i.test(c)) return "AA";
  if (/\bLevel\s+A\b|\(A\)/i.test(c)) return "A";
  const scMatch = c.match(/\b(\d+\.\d+\.\d+)\b/);
  const sc = scMatch ? scMatch[1] : "";
  if (["2.3.3", "1.4.6", "2.4.8", "2.4.9", "2.5.5"].includes(sc)) return "AAA";
  if (["1.4.3", "1.4.4", "1.4.5", "1.4.10", "1.4.11", "1.4.12", "1.4.13", "2.4.6", "2.4.7", "2.5.8", "3.2.4"].includes(sc)) return "AA";
  return "A";
}

function buildDeterministicDeltaRows(summary: RunSummary | null): { kind: string; before: number; after: number; delta: number }[] {
  if (!summary) return [];
  const beforeMap = summary.before_issues_by_kind || {};
  const afterMap = summary.after_issues_by_kind || {};
  const kinds = Array.from(new Set([...Object.keys(beforeMap), ...Object.keys(afterMap)])).sort();
  return kinds.map((kind) => {
    const before = Number(beforeMap[kind] ?? 0);
    const after = Number(afterMap[kind] ?? 0);
    return { kind, before, after, delta: after - before };
  });
}

export function buildJsonReport(payload: ReportPayload) {
  const { targetUrl, goal, persona, summary, patch, components } = payload;
  const steps = components
    .filter((c) => c.component === "PersonaMonologueCard")
    .reverse()
    .map((s) => ({
      step_id: s.props.stepId,
      phase: s.props.phase,
      step_number: s.props.stepNumber,
      action_summary: s.props.actionSummary,
      monologue: s.props.monologue,
      target_slip: s.props.targetSlip ?? null,
      decision: s.props.decision ?? null,
    }));

  const barriers = (patch?.barriers || []).map((b) => ({
    ...b,
    wcag_level: inferWcagLevel(b.wcag_criterion),
  }));
  const byLevel = barriers.reduce(
    (acc, b) => {
      acc[b.wcag_level] = (acc[b.wcag_level] || 0) + 1;
      return acc;
    },
    { A: 0, AA: 0, AAA: 0 } as Record<"A" | "AA" | "AAA", number>,
  );

  return {
    schema_version: "1.0",
    generated_at: new Date().toISOString(),
    tool: "Wayfinder Accessibility Studio",
    target_url: targetUrl,
    goal,
    persona: persona ? { id: persona.id, category: persona.category, label: persona.label, wcag_focus: persona.wcag_focus } : null,
    summary: summary
      ? {
          ...summary,
          deterministic_delta: buildDeterministicDeltaRows(summary),
        }
      : null,
    barriers_by_level: byLevel,
    barriers,
    timeline: steps,
    patch: patch
      ? {
          summary: patch.summary,
          expected_impact: patch.expected_impact,
          self_check_passed: patch.self_check_passed,
          css_patch: patch.css_patch,
          js_patch: patch.js_patch,
          unified_diff: patch.unified_diff,
        }
      : null,
  };
}

export function downloadJsonReport(payload: ReportPayload): void {
  const report = buildJsonReport(payload);
  const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "wayfinder-report.json";
  a.click();
  URL.revokeObjectURL(url);
}

export function buildMarkdownReport({
  targetUrl,
  goal,
  persona,
  summary,
  patch,
  components,
}: ReportPayload): string {
  const lines: string[] = [
    "# Wayfinder report: one task, before and after the repair",
    "",
    `- **Target URL:** \`${targetUrl}\``,
    `- **Persona Lens:** ${persona ? persona.label : "Accessibility Persona"}`,
    `- **User Goal:** ${goal}`,
  ];

  if (summary) {
    lines.push(
      `- **Before the repair:** \`${summary.before_status}\` (${summary.before_steps} steps · Decision 2 confidence ${Math.round(summary.before_goal_confidence * 100)}%)${summary.before_note ? ` ${summary.before_note}` : ""}`,
      `- **After the repair:** \`${summary.after_status}\` (${summary.after_steps} steps · Decision 2 confidence ${Math.round(summary.after_goal_confidence * 100)}%)${summary.after_note ? ` ${summary.after_note}` : ""}`,
      `- **Barriers Fixed:** ${summary.barriers_fixed} (${summary.total_duration_s.toFixed(1)}s total)`,
    );
    if (typeof summary.before_issues_count === "number" && summary.before_issues_count > 0) {
      lines.push(
        `- **Deterministic DOM Checks:** ${summary.before_issues_count} → ${summary.after_issues_count ?? 0} (${summary.resolved_issues_count ?? 0} resolved)`,
      );
    }
    if (typeof summary.before_axe_count === "number" && typeof summary.after_axe_count === "number") {
      lines.push(`- **axe-core (separate checker), elements with an error:** ${summary.before_axe_count} → ${summary.after_axe_count}`);
    }
    const openFindings = describeOpenFindings(summary.remaining_findings);
    if (openFindings.length) {
      lines.push(`- **Still Open (${openFindings.length}):** ${openFindings.map((f) => `\`${f.selector}\` ${f.text}`).join("; ")}`);
    }
    if ((summary.repair_attempts ?? 0) > 0) {
      lines.push(`- **Targeted Repair Passes:** ${summary.repair_attempts}`);
    }
    if (summary.wcag_criteria_fixed.length) {
      lines.push(`- **Rules with no open finding after the repair:** ${summary.wcag_criteria_fixed.join(", ")}`);
    }
  }

  const deltaRows = buildDeterministicDeltaRows(summary);
  if (deltaRows.length) {
    lines.push("", "## Deterministic Before → After Breakdown", "");
    lines.push("| Check | Before | After | Delta |");
    lines.push("|---|---:|---:|---:|");
    for (const r of deltaRows) {
      const d = r.delta === 0 ? "0" : r.delta > 0 ? `+${r.delta}` : `−${Math.abs(r.delta)}`;
      lines.push(`| \`${r.kind}\` | ${r.before} | ${r.after} | ${d} |`);
    }
  }

  if (patch && patch.barriers.length) {
    lines.push("", "## Diagnosed WCAG 2.2 Barriers", "");
    lines.push("| Criterion | Level | Severity | Selector | Issue | Fix |");
    lines.push("|---|---|---|---|---|---|");
    for (const b of patch.barriers) {
      lines.push(`| ${b.wcag_criterion} | ${inferWcagLevel(b.wcag_criterion)} | ${b.severity} | \`${b.selector}\` | ${b.title} — ${b.explanation} | ${b.fix_label} |`);
    }
  }

  const steps = components
    .filter((c) => c.component === "PersonaMonologueCard")
    .reverse();
  if (steps.length) {
    lines.push("", "## First-Person Journey Timeline", "");
    for (const s of steps) {
      const p = s.props;
      const dec = p.decision
        ? ` [Decision 2: ${p.decision.latency_ms}ms, barrier=${p.decision.primary_barrier_type}, goal=${Math.round(p.decision.goal_completed * 100)}%]`
        : "";
      lines.push(`- **${String(p.phase).toUpperCase()} Step ${p.stepNumber}** (${p.actionSummary}): “${p.monologue}”${dec}`);
    }
  }

  if (patch && (patch.css_patch || patch.js_patch || patch.unified_diff)) {
    lines.push("", "## Verified Patch", "");
    if (patch.unified_diff) {
      lines.push("```diff", formatReadableDiff(patch.unified_diff), "```");
    } else {
      if (patch.css_patch) lines.push("```css", formatReadableCss(patch.css_patch), "```");
      if (patch.js_patch) lines.push("```js", patch.js_patch.trim(), "```");
    }
  }

  lines.push("", "---", "*Generated by Wayfinder — powered by the Gemini API.*");
  return lines.join("\n");
}

export function buildHtmlReport(payload: ReportPayload): string {
  const { targetUrl, goal, persona, summary, patch, components, beforeWipeSrc, afterWipeSrc } = payload;
  const generatedAt = new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC";
  const steps = components
    .filter((c) => c.component === "PersonaMonologueCard")
    .reverse();

  const barriersRows = (patch?.barriers || [])
    .map(
      (b) => `<tr>
        <th scope="row"><span class="badge">${escHtml(b.wcag_criterion)}</span></th>
        <td><span class="badge amber">Level ${escHtml(inferWcagLevel(b.wcag_criterion))}</span></td>
        <td>${escHtml(b.severity)}</td>
        <td><code>${escHtml(b.selector)}</code></td>
        <td class="cell-issue"><strong>${escHtml(b.title)}</strong><div class="muted">${escHtml(b.explanation)}</div></td>
        <td><span class="badge ok">${escHtml(b.fix_label)}</span></td>
      </tr>`,
    )
    .join("");

  const deltaTableRows = buildDeterministicDeltaRows(summary)
    .map((r) => {
      const d = r.delta === 0 ? "0" : r.delta > 0 ? `+${r.delta}` : `−${Math.abs(r.delta)}`;
      const cls = r.delta < 0 ? "ok-txt" : r.delta > 0 ? "err" : "muted";
      return `<tr><th scope="row"><code>${escHtml(r.kind)}</code></th><td class="num">${r.before}</td><td class="num">${r.after}</td><td class="num mono ${cls}">${d}</td></tr>`;
    })
    .join("");

  const stepItems = steps
    .map((s) => {
      const p = s.props;
      const d = p.decision;
      const compactAction = p.actionSummary || "";
      return `<li class="step ${p.phase === "after" ? "after" : "before"}">
        <div class="step-head">
          <span class="badge ${p.phase === "after" ? "ok" : ""}">${escHtml(String(p.phase).toUpperCase())} · STEP ${escHtml(p.stepNumber)}</span>
          <span class="mono muted action-pill">${escHtml(compactAction)}</span>
          ${d ? `<span class="badge amber">Decision 2 · ${escHtml(d.latency_ms)}ms · Goal ${Math.round(d.goal_completed * 100)}%</span>` : ""}
        </div>
        <p>“${escHtml(p.monologue)}”</p>
        ${p.targetSlip ? `<p class="err">⚠ ${escHtml(p.targetSlip)}</p>` : ""}
      </li>`;
    })
    .join("");

  const screenshotsHtml =
    beforeWipeSrc && afterWipeSrc
      ? `<section class="card">
          <h2>Before / After Live Surgery Visual Proof</h2>
          <div class="shots">
            <figure><figcaption class="err">Before Live Patch</figcaption><img src="${beforeWipeSrc}" alt="Screenshot before Wayfinder live accessibility patch" /></figure>
            <figure><figcaption class="ok-txt">After Live Patch</figcaption><img src="${afterWipeSrc}" alt="Screenshot after Wayfinder live accessibility patch" /></figure>
          </div>
        </section>`
      : "";

  const patchCode = patch?.unified_diff
    ? formatReadableDiff(patch.unified_diff)
    : [
        patch?.css_patch ? `/* CSS */\n${formatReadableCss(patch.css_patch)}` : "",
        patch?.js_patch ? `/* JS */\n${patch.js_patch.trim()}` : "",
      ]
        .filter(Boolean)
        .join("\n\n");

  return `<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Wayfinder WCAG 2.2 Report — ${escHtml(targetUrl)}</title>
<style>
  :root { color-scheme: light dark; --bg:#f8f7f4; --card:#ffffff; --surface:#f1f3f5; --ink:#14171c; --muted:#4b5563; --line:#d1d5db; --cobalt:#1d4ed8; --ok:#047857; --err:#b91c1c; --amber:#b45309; }
  @media (prefers-color-scheme: dark) { :root { --bg:#0e1116; --card:#161b22; --surface:#1f2631; --ink:#f4f6f8; --muted:#9ca3af; --line:#2d3542; --cobalt:#60a5fa; --ok:#34d399; --err:#f87171; --amber:#fbbf24; } }
  * { box-sizing: border-box; }
  html, body { max-width: 100%; overflow-wrap: break-word; }
  body { margin:0; padding:28px 18px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background:var(--bg); color:var(--ink); line-height:1.5; }
  .wrap { max-width: 1020px; width: 100%; margin: 0 auto; display: flex; flex-direction: column; gap: 16px; }
  .card { min-width: 0; max-width: 100%; background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 20px; }
  h1 { margin: 8px 0 8px; font-size: 24px; line-height: 1.25; text-wrap: balance; }
  h2 { margin: 0 0 12px; font-size: 17px; line-height: 1.3; text-wrap: balance; }
  p, li { text-wrap: pretty; }
  .muted { color: var(--muted); font-size: 13px; }
  .mono, code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  :where(a, code, .mono) { overflow-wrap: anywhere; word-break: break-word; }
  .meta { display:grid; grid-template-columns: repeat(auto-fit, minmax(min(180px, 100%), 1fr)); gap: 10px; margin-top: 14px; }
  .kpi { min-width: 0; padding: 12px; border: 1px solid var(--line); border-radius: 8px; }
  .kpi .lbl { font-size: 11px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); font-weight: 700; }
  .kpi .val { font-size: 17px; font-weight: 800; margin-top: 2px; }
  .ok-txt { color: var(--ok); }
  .err { color: var(--err); }
  .badge { display:inline-block; max-width:100%; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; border:1px solid var(--cobalt); color:var(--cobalt); white-space:normal; overflow-wrap:break-word; }
  .badge.ok { border-color:var(--ok); color:var(--ok); }
  .badge.amber { border-color:var(--amber); color:var(--amber); }
  .table-wrapper { overflow-x: auto; max-inline-size: 100%; container-type: inline-size; }
  .table-wrapper:focus-visible, pre:focus-visible { outline: 3px solid var(--cobalt); outline-offset: 2px; }
  table { width:100%; border-collapse: separate; border-spacing: 0; font-size: 13px; }
  th, td { text-align:left; padding:10px; border-bottom:1px solid var(--line); vertical-align:top; }
  thead th { font-size: 11px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); background: var(--surface); }
  tbody th { font-weight: 600; }
  .num { text-align: right; white-space: nowrap; }
  .delta-table th:first-child, .delta-table td:first-child { overflow-wrap: anywhere; }
  .barriers-table {
    --label-2: "Level";
    --label-3: "Severity";
    --label-4: "Selector";
    --label-5: "Issue";
    --label-6: "Fix";
  }
  @container (width < 600px) {
    .barriers-table, .barriers-table thead, .barriers-table tbody, .barriers-table tr, .barriers-table th, .barriers-table td { display: block; width: 100%; }
    .barriers-table thead { display: none; }
    .barriers-table tr { margin-block-end: 12px; border: 1px solid var(--line); border-radius: 10px; overflow: hidden; background: var(--card); }
    .barriers-table tr:last-child { margin-block-end: 0; }
    .barriers-table tbody th { background: var(--surface); padding: 10px 12px; border-bottom: 1px solid var(--line); }
    .barriers-table td { display: grid; grid-template-columns: 78px minmax(0, 1fr); gap: 8px; align-items: baseline; padding: 8px 12px; border-bottom: 1px solid var(--line); }
    .barriers-table td:last-child { border-bottom: none; }
    .barriers-table td::before { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .03em; color: var(--muted); }
    .barriers-table td:nth-child(2)::before { content: var(--label-2); }
    .barriers-table td:nth-child(3)::before { content: var(--label-3); }
    .barriers-table td:nth-child(4)::before { content: var(--label-4); }
    .barriers-table td:nth-child(5)::before { content: var(--label-5); }
    .barriers-table td:nth-child(6)::before { content: var(--label-6); }
    .barriers-table td.cell-issue { display: block; }
    .barriers-table td.cell-issue::before { display: block; margin-bottom: 4px; }
  }
  .shots { display:grid; grid-template-columns: repeat(auto-fit, minmax(min(260px, 100%), 1fr)); gap: 14px; }
  figure { margin:0; min-width: 0; }
  figcaption { font-weight:700; font-size:12px; margin-bottom:6px; text-transform:uppercase; }
  img { max-inline-size: 100%; height: auto; display: block; }
  figure img { width:100%; border-radius:8px; border:1px solid var(--line); }
  ul.timeline { list-style:none; padding:0; margin:0; display:flex; flex-direction:column; gap:10px; }
  li.step { min-width: 0; padding:12px; border-radius:8px; border:1px solid var(--line); border-left:4px solid var(--cobalt); }
  li.step.after { border-left-color: var(--ok); }
  .step-head { display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin-bottom:6px; }
  .step-head > * { min-width: 0; max-width: 100%; }
  .action-pill { font-size: 12px; }
  li.step p { margin: 4px 0 0; }
  pre { margin: 0; max-inline-size: 100%; overflow-x: auto; white-space: pre-wrap; overflow-wrap: anywhere; padding:12px; border-radius:8px; border:1px solid var(--line); font-size:12px; line-height:1.5; background:rgba(127,127,127,0.08); }
  @media (max-width: 640px) {
    body { padding: 14px 10px; }
    .card { padding: 14px; border-radius: 10px; }
    h1 { font-size: 20px; }
    .kpi .val { font-size: 15px; }
    .delta-table th, .delta-table td { padding: 8px 6px; font-size: 12px; }
  }
  @media print { body { padding: 0; } .card { break-inside: avoid; } }
</style>
</head>
<body>
<main class="wrap">
  <section class="card">
    <span class="badge ok">WAYFINDER AUDIT REPORT</span>
    <h1>One task, before and after the repair</h1>
    <p>This report shows what automatic checks and one simulated user found. It is not a statement of WCAG conformance.</p>
    <div class="muted">Generated ${escHtml(generatedAt)} · Target: <code>${escHtml(targetUrl)}</code> · Persona: <strong>${escHtml(persona?.label || "Accessibility Persona")}</strong></div>
    <p style="margin:10px 0 0"><strong>User Goal:</strong> ${escHtml(goal)}</p>
    ${summary ? `<div class="meta">
      <div class="kpi"><div class="lbl">Before the repair</div><div class="val err">${escHtml(summary.before_status.toUpperCase())} (${summary.before_steps} steps · ${Math.round(summary.before_goal_confidence * 100)}%)</div>${summary.before_note ? `<div class="lbl">${escHtml(summary.before_note)}</div>` : ""}</div>
      <div class="kpi"><div class="lbl">After the repair</div><div class="val ok-txt">${escHtml(summary.after_status.toUpperCase())} (${summary.after_steps} steps · ${Math.round(summary.after_goal_confidence * 100)}%)</div>${summary.after_note ? `<div class="lbl">${escHtml(summary.after_note)}</div>` : ""}</div>
      <div class="kpi"><div class="lbl">Barriers Fixed</div><div class="val">${summary.barriers_fixed} WCAG items</div></div>
      ${typeof summary.before_issues_count === "number" && summary.before_issues_count > 0 ? `<div class="kpi"><div class="lbl">DOM Check Delta</div><div class="val mono ok-txt">${summary.before_issues_count} → ${summary.after_issues_count ?? 0} (−${summary.resolved_issues_count ?? 0})</div></div>` : ""}
      ${typeof summary.before_axe_count === "number" && typeof summary.after_axe_count === "number" ? `<div class="kpi"><div class="lbl">axe-core (separate checker), elements with an error</div><div class="val mono">${summary.before_axe_count} → ${summary.after_axe_count}</div></div>` : ""}
      <div class="kpi"><div class="lbl">Total Duration</div><div class="val mono">${summary.total_duration_s.toFixed(1)}s</div></div>
    </div>${summary.remaining_findings?.length ? `
    <p><strong>Still open after the repair (${summary.remaining_findings.length})</strong></p>
    <ul>${describeOpenFindings(summary.remaining_findings).map((f) => `<li><code>${escHtml(f.selector)}</code> ${escHtml(f.text)}</li>`).join("")}</ul>` : ""}` : ""}
  </section>
  ${screenshotsHtml}
  ${deltaTableRows ? `<section class="card"><h2 id="delta-heading">Deterministic Before → After Breakdown</h2><div class="table-wrapper" tabindex="0" role="region" aria-labelledby="delta-heading"><table class="delta-table"><thead><tr><th scope="col">Probe Check</th><th scope="col" class="num">Before</th><th scope="col" class="num">After</th><th scope="col" class="num">Delta</th></tr></thead><tbody>${deltaTableRows}</tbody></table></div></section>` : ""}
  ${barriersRows ? `<section class="card"><h2 id="barriers-heading">Diagnosed WCAG 2.2 Barriers</h2><div class="table-wrapper" tabindex="0" role="region" aria-labelledby="barriers-heading"><table class="barriers-table"><thead><tr><th scope="col">Criterion</th><th scope="col">Level</th><th scope="col">Severity</th><th scope="col">Selector</th><th scope="col">Issue</th><th scope="col">Fix</th></tr></thead><tbody>${barriersRows}</tbody></table></div></section>` : ""}
  ${stepItems ? `<section class="card"><h2>First-Person Journey Timeline</h2><ul class="timeline">${stepItems}</ul></section>` : ""}
  ${patchCode ? `<section class="card"><h2>Verified Runtime Patch</h2><pre tabindex="0">${escHtml(patchCode)}</pre></section>` : ""}
  <footer class="muted" style="text-align:center">Generated by Wayfinder — powered by the Gemini API (gemini-helium, gemini-decision-2, gemini-4-neon, gemini-3.8-flash-tts).</footer>
</main>
</body>
</html>`;
}

export function downloadHtmlReport(payload: ReportPayload): void {
  const html = buildHtmlReport(payload);
  const blob = new Blob([html], { type: "text/html;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `wayfinder-report-${Date.now()}.html`;
  a.click();
  URL.revokeObjectURL(url);
}
