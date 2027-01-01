import type { A2UIComponent, PatchProposal, PersonaOption, RunSummary } from "../types";

function escHtml(val: unknown): string {
  return String(val ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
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
    "# Wayfinder WCAG 2.2 Accessibility Audit Report",
    "",
    `- **Target URL:** \`${targetUrl}\``,
    `- **Persona Lens:** ${persona ? persona.label : "Accessibility Persona"}`,
    `- **User Goal:** ${goal}`,
  ];

  if (summary) {
    lines.push(
      `- **Before Patch:** \`${summary.before_status}\` (${summary.before_steps} steps · Decision 2 confidence ${Math.round(summary.before_goal_confidence * 100)}%)`,
      `- **After Live Heal:** \`${summary.after_status}\` (${summary.after_steps} steps · Decision 2 confidence ${Math.round(summary.after_goal_confidence * 100)}%)`,
      `- **Barriers Fixed:** ${summary.barriers_fixed} (${summary.total_duration_s.toFixed(1)}s total)`,
    );
    if (typeof summary.before_issues_count === "number" && summary.before_issues_count > 0) {
      lines.push(
        `- **Deterministic DOM Checks:** ${summary.before_issues_count} → ${summary.after_issues_count ?? 0} (${summary.resolved_issues_count ?? 0} resolved)`,
      );
    }
    if ((summary.repair_attempts ?? 0) > 0) {
      lines.push(`- **Targeted Repair Passes:** ${summary.repair_attempts}`);
    }
    if (summary.wcag_criteria_fixed.length) {
      lines.push(`- **WCAG Criteria Resolved:** ${summary.wcag_criteria_fixed.join(", ")}`);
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
      lines.push("```diff", patch.unified_diff.trim(), "```");
    } else {
      if (patch.css_patch) lines.push("```css", patch.css_patch.trim(), "```");
      if (patch.js_patch) lines.push("```js", patch.js_patch.trim(), "```");
    }
  }

  lines.push("", "---", "*Generated by Wayfinder — powered by the Gemini API.*");
  return lines.join("\n");
}

export function downloadHtmlReport(payload: ReportPayload): void {
  const { targetUrl, goal, persona, summary, patch, components, beforeWipeSrc, afterWipeSrc } = payload;
  const generatedAt = new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC";
  const steps = components
    .filter((c) => c.component === "PersonaMonologueCard")
    .reverse();

  const barriersRows = (patch?.barriers || [])
    .map(
      (b) => `<tr>
        <td><span class="badge">${escHtml(b.wcag_criterion)}</span></td>
        <td><span class="badge amber">Level ${escHtml(inferWcagLevel(b.wcag_criterion))}</span></td>
        <td>${escHtml(b.severity)}</td>
        <td><code>${escHtml(b.selector)}</code></td>
        <td><strong>${escHtml(b.title)}</strong><div class="muted">${escHtml(b.explanation)}</div></td>
        <td><span class="badge ok">${escHtml(b.fix_label)}</span></td>
      </tr>`,
    )
    .join("");

  const deltaTableRows = buildDeterministicDeltaRows(summary)
    .map((r) => {
      const d = r.delta === 0 ? "0" : r.delta > 0 ? `+${r.delta}` : `−${Math.abs(r.delta)}`;
      const cls = r.delta < 0 ? "ok-txt" : r.delta > 0 ? "err" : "muted";
      return `<tr><td><code>${escHtml(r.kind)}</code></td><td>${r.before}</td><td>${r.after}</td><td class="mono ${cls}">${d}</td></tr>`;
    })
    .join("");

  const stepItems = steps
    .map((s) => {
      const p = s.props;
      const d = p.decision;
      return `<li class="step ${p.phase === "after" ? "after" : "before"}">
        <div class="step-head">
          <span class="badge ${p.phase === "after" ? "ok" : ""}">${escHtml(String(p.phase).toUpperCase())} · STEP ${escHtml(p.stepNumber)}</span>
          <span class="mono muted">${escHtml(p.actionSummary)}</span>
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

  const patchCode = patch?.unified_diff || [patch?.css_patch ? `/* CSS */\n${patch.css_patch}` : "", patch?.js_patch ? `/* JS */\n${patch.js_patch}` : ""].filter(Boolean).join("\n\n");

  const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Wayfinder WCAG 2.2 Report — ${escHtml(targetUrl)}</title>
<style>
  :root { color-scheme: light dark; --bg:#f8f7f4; --card:#ffffff; --ink:#14171c; --muted:#4b5563; --line:#d1d5db; --cobalt:#1d4ed8; --ok:#047857; --err:#b91c1c; --amber:#b45309; }
  @media (prefers-color-scheme: dark) { :root { --bg:#0e1116; --card:#161b22; --ink:#f4f6f8; --muted:#9ca3af; --line:#2d3542; --cobalt:#60a5fa; --ok:#34d399; --err:#f87171; --amber:#fbbf24; } }
  * { box-sizing: border-box; }
  body { margin:0; padding:32px 20px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background:var(--bg); color:var(--ink); line-height:1.5; }
  .wrap { max-width: 1020px; margin: 0 auto; display: flex; flex-direction: column; gap: 20px; }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 12px; padding: 20px; }
  h1 { margin: 0 0 8px; font-size: 24px; }
  h2 { margin: 0 0 12px; font-size: 17px; }
  .muted { color: var(--muted); font-size: 13px; }
  .mono, code, pre { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .meta { display:grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-top: 14px; }
  .kpi { padding: 12px; border: 1px solid var(--line); border-radius: 8px; }
  .kpi .lbl { font-size: 11px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); font-weight: 700; }
  .kpi .val { font-size: 18px; font-weight: 800; margin-top: 2px; }
  .ok-txt { color: var(--ok); }
  .err { color: var(--err); }
  .badge { display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; border:1px solid var(--cobalt); color:var(--cobalt); }
  .badge.ok { border-color:var(--ok); color:var(--ok); }
  .badge.amber { border-color:var(--amber); color:var(--amber); }
  table { width:100%; border-collapse: collapse; font-size: 13px; }
  th, td { text-align:left; padding:10px; border-bottom:1px solid var(--line); vertical-align:top; }
  .shots { display:grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }
  figure { margin:0; }
  figcaption { font-weight:700; font-size:12px; margin-bottom:6px; text-transform:uppercase; }
  figure img { width:100%; border-radius:8px; border:1px solid var(--line); }
  ul.timeline { list-style:none; padding:0; margin:0; display:flex; flex-direction:column; gap:10px; }
  li.step { padding:12px; border-radius:8px; border:1px solid var(--line); border-left:4px solid var(--cobalt); }
  li.step.after { border-left-color: var(--ok); }
  .step-head { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:4px; }
  li.step p { margin: 4px 0 0; }
  pre { overflow-x:auto; padding:14px; border-radius:8px; border:1px solid var(--line); font-size:12px; background:rgba(0,0,0,0.06); }
  @media print { body { padding: 0; } .card { break-inside: avoid; } }
</style>
</head>
<body>
<main class="wrap">
  <section class="card">
    <span class="badge ok">WAYFINDER AUDIT REPORT</span>
    <h1>WCAG 2.2 Verification &amp; Live Surgery Summary</h1>
    <div class="muted">Generated ${escHtml(generatedAt)} · Target: <code>${escHtml(targetUrl)}</code> · Persona: <strong>${escHtml(persona?.label || "Accessibility Persona")}</strong></div>
    <p style="margin:10px 0 0"><strong>User Goal:</strong> ${escHtml(goal)}</p>
    ${summary ? `<div class="meta">
      <div class="kpi"><div class="lbl">Before Patch</div><div class="val err">${escHtml(summary.before_status.toUpperCase())} (${summary.before_steps} steps · ${Math.round(summary.before_goal_confidence * 100)}%)</div></div>
      <div class="kpi"><div class="lbl">After Live Heal</div><div class="val ok-txt">${escHtml(summary.after_status.toUpperCase())} (${summary.after_steps} steps · ${Math.round(summary.after_goal_confidence * 100)}%)</div></div>
      <div class="kpi"><div class="lbl">Barriers Fixed</div><div class="val">${summary.barriers_fixed} WCAG items</div></div>
      ${typeof summary.before_issues_count === "number" && summary.before_issues_count > 0 ? `<div class="kpi"><div class="lbl">DOM Check Delta</div><div class="val mono ok-txt">${summary.before_issues_count} → ${summary.after_issues_count ?? 0} (−${summary.resolved_issues_count ?? 0})</div></div>` : ""}
      <div class="kpi"><div class="lbl">Total Duration</div><div class="val mono">${summary.total_duration_s.toFixed(1)}s</div></div>
    </div>` : ""}
  </section>
  ${screenshotsHtml}
  ${deltaTableRows ? `<section class="card"><h2>Deterministic Before → After Breakdown</h2><table><thead><tr><th>Probe Check</th><th>Before</th><th>After</th><th>Delta</th></tr></thead><tbody>${deltaTableRows}</tbody></table></section>` : ""}
  ${barriersRows ? `<section class="card"><h2>Diagnosed WCAG 2.2 Barriers</h2><table><thead><tr><th>Criterion</th><th>Level</th><th>Severity</th><th>Selector</th><th>Issue</th><th>Fix</th></tr></thead><tbody>${barriersRows}</tbody></table></section>` : ""}
  ${stepItems ? `<section class="card"><h2>First-Person Journey Timeline</h2><ul class="timeline">${stepItems}</ul></section>` : ""}
  ${patchCode ? `<section class="card"><h2>Verified Runtime Patch</h2><pre>${escHtml(patchCode)}</pre></section>` : ""}
  <footer class="muted" style="text-align:center">Generated by Wayfinder — powered by the Gemini API (gemini-helium, gemini-decision-2, gemini-4-neon, gemini-3.8-flash-tts).</footer>
</main>
</body>
</html>`;

  const blob = new Blob([html], { type: "text/html;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `wayfinder-report-${Date.now()}.html`;
  a.click();
  URL.revokeObjectURL(url);
}
