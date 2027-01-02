import { useRef, useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Code2,
  Copy,
  Crosshair,
  Download,
  ExternalLink,
  Eye,
  GitPullRequest,
  Play,
  Power,
  Volume2,
  XCircle,
} from "lucide-react";
import { StrengthSlider } from "./StrengthSlider";
import type { A2UIComponent, PersonaOption } from "../types";
import { formatReadableCss } from "../utils/exportReport";
import { describeOpenFindings } from "../utils/openFindings";
import { onRovingKeyDown } from "../utils/rovingKeys";

interface A2UIRendererProps {
  components: A2UIComponent[];
  selectedPersona: PersonaOption | null;
  previewIssuesCount: number | null;
  isRunning: boolean;
  scrubStepId?: string | null;
  stepFrames?: Record<string, string>;
  onSelectStep?: (stepId: string | null) => void;
  onExportHtml?: () => void;
  onExportJson?: () => void;
  onCopyMarkdown?: () => Promise<void>;
  severity: number;
  onChangeSeverity: (value: number) => void;
  onStartAudit: () => void;
  onWatchStory: () => void;
  onQuickScan?: () => void;
  onAction: (actionName: string, context?: Record<string, unknown>) => void;
  onOpenPRDialog: () => void;
  onReplayAudio: (stepId: string) => void;
}

type MobileTab = "feed" | "barriers" | "heal";

export function A2UIRenderer({
  components,
  selectedPersona,
  previewIssuesCount,
  severity,
  onChangeSeverity,
  isRunning,
  scrubStepId,
  stepFrames,
  onSelectStep,
  onExportHtml,
  onExportJson,
  onCopyMarkdown,
  onStartAudit,
  onWatchStory,
  onQuickScan,
  onAction,
  onOpenPRDialog,
  onReplayAudio,
}: A2UIRendererProps) {
  const [mobileTab, setMobileTab] = useState<MobileTab>("feed");
  const headingRef = useRef<HTMLHeadingElement | null>(null);

  // The card with the button goes away when the audit starts. Keep the keyboard focus in this panel.
  const startAudit = (start: () => void = onStartAudit) => {
    start();
    headingRef.current?.focus({ preventScroll: true });
  };
  const [mdCopied, setMdCopied] = useState(false);

  const handleCopyMd = async () => {
    if (!onCopyMarkdown) return;
    await onCopyMarkdown();
    setMdCopied(true);
    setTimeout(() => setMdCopied(false), 1800);
  };

  const filtered = components.filter((c) => {
    if (typeof window !== "undefined" && window.innerWidth >= 768) return true;
    if (mobileTab === "feed") return c.component === "PersonaMonologueCard" || c.component === "VerificationProofCard" || c.component === "QuickScanSummaryCard";
    if (mobileTab === "barriers") return c.component === "BarrierDiagnosisCard" || c.component === "QuickScanSummaryCard";
    return c.component === "PatchDiffCard" || c.component === "CodePRCard" || c.component === "VerificationProofCard";
  });

  const barrierCount = components.filter((c) => c.component === "BarrierDiagnosisCard").length;

  return (
    <aside className="inspector-column" aria-label="Audit details">
      <div className="inspector-header">
        <h2 ref={headingRef} tabIndex={-1}>{components.length === 0 ? "About this lens" : "What happened"}</h2>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          {onQuickScan && (
            <button
              type="button"
              className="btn-secondary"
              disabled={isRunning}
              onClick={onQuickScan}
              title="Run instant deterministic WCAG 2.2 A/AA/AAA probe (0 AI tokens)"
              style={{ minHeight: 28, padding: "2px 9px", fontSize: 12 }}
            >
              Quick Scan (no AI)
            </button>
          )}
        </div>
      </div>

      {components.length > 0 && (
        <div className="inspector-tabs" role="tablist" aria-label="Inspector sections" onKeyDown={onRovingKeyDown}>
          <button
            type="button"
            role="tab"
            aria-selected={mobileTab === "feed"}
            tabIndex={mobileTab === "feed" ? 0 : -1}
            onClick={() => setMobileTab("feed")}
          >
            Live Feed
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mobileTab === "barriers"}
            tabIndex={mobileTab === "barriers" ? 0 : -1}
            onClick={() => setMobileTab("barriers")}
          >
            Barriers ({barrierCount})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mobileTab === "heal"}
            tabIndex={mobileTab === "heal" ? 0 : -1}
            onClick={() => setMobileTab("heal")}
          >
            Heal &amp; PR
          </button>
        </div>
      )}

      <div className="inspector-scroll">
        {components.length === 0 ? (
          selectedPersona ? (
            <article className="a2ui-card empathy-guide-card">
              <div className="card-top-row">
                <span className="status-chip cobalt">
                  <Eye size={13} aria-hidden="true" />
                  {selectedPersona.category.toUpperCase()} · {selectedPersona.short_label}
                </span>
                {previewIssuesCount !== null && (
                  <span className={`status-chip ${previewIssuesCount > 0 ? "danger" : "success"}`}>
                    {previewIssuesCount} findings
                  </span>
                )}
              </div>

              <h3 className="card-title" style={{ fontSize: 16 }}>
                {selectedPersona.label}
              </h3>
              <p className="card-body">{selectedPersona.description}</p>

              <StrengthSlider value={severity} onChange={onChangeSeverity} />

              {!isRunning && <div className="story-start">
                <button type="button" className="primary-cta" onClick={() => startAudit(onWatchStory)}>
                  <Play size={15} aria-hidden="true" />
                  <span>Watch Gemini get blocked, then repair the page</span>
                </button>
                <p>Voice Control on Nimbus Cloud. About 70 seconds.</p>
              </div>}

              <div className="challenge-box">
                <span className="challenge-label">TRY THIS RIGHT NOW</span>
                <p>{selectedPersona.try_it_prompt}</p>
              </div>

              <p className="card-body" style={{ fontSize: 12 }}>
                <strong>Who this affects:</strong> {selectedPersona.who_it_helps}
              </p>
              <p className="card-body" style={{ fontSize: 12 }}>
                A lens shows barriers, not what it is like to have a disability.
              </p>

              <div className="decision-row">
                {selectedPersona.wcag_focus.map((w) => (
                  <span key={w} className="status-chip amber">
                    {w}
                  </span>
                ))}
              </div>

              <div className="card-actions" style={{ marginTop: 6 }}>
                <button
                  type="button"
                  className="btn-secondary empathy-run-btn"
                  disabled={isRunning}
                  onClick={() => startAudit()}
                >
                  <Play size={14} aria-hidden="true" />
                  <span>Run the audit</span>
                </button>
              </div>
            </article>
          ) : (
            <div className="a2ui-card">
              <h3 className="card-title">Ready to stream A2UI diagnostics</h3>
              <p className="card-body">Select a disability lens above to experience the site firsthand.</p>
            </div>
          )
        ) : (
          filtered.map((item) => {
            const p = item.props;

            if (item.component === "QuickScanSummaryCard") {
              const byLevel = (p.byLevel as Record<string, number>) || { A: 0, AA: 0, AAA: 0 };
              const total = Number(p.totalIssues || 0);
              return (
                <article key={item.id} className={`a2ui-card ${total === 0 ? "proof-pass" : ""}`}>
                  <div className="card-top-row">
                    <span className={`status-chip ${total === 0 ? "success" : "cobalt"}`}>
                      QUICK SCAN · NO AI
                    </span>
                    <span className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                      {String(p.durationMs ?? 0)}ms
                    </span>
                  </div>
                  <h3 className="card-title">
                    {total === 0 ? "No findings" : `${total} WCAG 2.2 findings`}
                  </h3>
                  {total === 0 && (
                    <p className="card-body">Automatic checks find only a part of all problems. Test the page with people too.</p>
                  )}
                  <div className="decision-row" aria-label="Issues by WCAG conformance level">
                    <span className={`status-chip ${(byLevel.A ?? 0) > 0 ? "danger" : "success"}`}>
                      Level A: {byLevel.A ?? 0}
                    </span>
                    <span className={`status-chip ${(byLevel.AA ?? 0) > 0 ? "amber" : "success"}`}>
                      Level AA: {byLevel.AA ?? 0}
                    </span>
                    <span className={`status-chip ${(byLevel.AAA ?? 0) > 0 ? "cobalt" : "success"}`}>
                      Level AAA: {byLevel.AAA ?? 0}
                    </span>
                  </div>
                  <p className="card-body" style={{ fontSize: 12 }}>
                    Tab audit: <strong>{String(p.tabStopsVisited ?? 0)}</strong> stops
                    {p.focusTrapDetected ? " · Focus trap detected!" : " · no loop trap"}
                    {Number(p.invisibleFocusCount || 0) > 0 ? ` · ${String(p.invisibleFocusCount)} hidden focus rings` : ""}
                    {Number(p.skippedClickablesCount || 0) > 0 ? ` · ${String(p.skippedClickablesCount)} skipped controls` : ""}
                  </p>
                  <div className="card-actions">
                    <button type="button" className="btn-emerald" disabled={isRunning} onClick={() => startAudit()}>
                      <Play size={13} aria-hidden="true" />
                      <span>Run the audit</span>
                    </button>
                    {onQuickScan && (
                      <button type="button" className="btn-secondary" disabled={isRunning} onClick={onQuickScan}>
                        <span>Re-scan</span>
                      </button>
                    )}
                  </div>
                </article>
              );
            }

            if (item.component === "VerificationProofCard") {
              const healed = p.afterStatus === "completed";
              const openFindings = describeOpenFindings(p.remainingFindings);
              return (
                <article key={item.id} className={`a2ui-card ${healed ? "proof-pass" : ""}`}>
                  <div className="card-top-row">
                    <span className={`status-chip ${healed ? "success" : "amber"}`}>
                      {healed ? <CheckCircle2 size={13} aria-hidden="true" /> : <AlertTriangle size={13} aria-hidden="true" />}
                      {healed ? "REPAIR WORKS" : "REPAIR RESULT"}
                    </span>
                    <span className="mono" style={{ fontSize: 12 }}>
                      {p.totalDurationS}s total
                    </span>
                  </div>

                  <h3 className="card-title">
                    {p.beforeStatus === "blocked" ? "Blocked" : "Completed"} → {healed ? "Completed" : "Blocked"}
                  </h3>
                  <div className="proof-grid">
                    <div className="proof-metric">
                      <span className="label">Before the repair</span>
                      <span className="val" style={{ color: p.beforeStatus === "blocked" ? "var(--accent-danger)" : undefined }}>
                        {p.beforeStatus === "blocked" ? "✕ Blocked" : "✓ Completed"} ({p.beforeSteps} step{p.beforeSteps === 1 ? "" : "s"})
                      </span>
                      {p.beforeNote && <span className="proof-note">{p.beforeNote}</span>}
                    </div>
                    <div className="proof-metric">
                      <span className="label">After the repair</span>
                      <span className="val" style={{ color: p.afterStatus === "completed" ? "var(--accent-emerald)" : "var(--accent-danger)" }}>
                        {p.afterStatus === "completed" ? "✓ Completed" : p.afterStatus} ({p.afterSteps} step{p.afterSteps === 1 ? "" : "s"})
                      </span>
                      {p.afterNote && <span className="proof-note">{p.afterNote}</span>}
                    </div>
                  </div>

                  <p className="card-body">
                    Fixed <strong>{p.barriersFixed}</strong> barrier{p.barriersFixed === 1 ? "" : "s"} · Goal reached
                    (Gemini Decision 2): <span className="mono">{p.beforeGoalConfidence}% → {p.afterGoalConfidence}%</span>
                    {typeof p.beforeIssuesCount === "number" && p.beforeIssuesCount > 0 && (
                      <>
                        {" "}· Findings:{" "}
                        <span className="mono">
                          {p.beforeIssuesCount} → {p.afterIssuesCount}
                          {p.resolvedIssuesCount > 0 ? ` (−${p.resolvedIssuesCount})` : ""}
                        </span>
                      </>
                    )}
                    {typeof p.beforeAxeCount === "number" && typeof p.afterAxeCount === "number" && (
                      <>
                        {" "}· Separate checker (axe-core):{" "}
                        <span className="mono">
                          {p.beforeAxeCount} → {p.afterAxeCount}
                        </span>
                      </>
                    )}
                    {p.repairAttempts > 0 && (
                      <> · Auto-repaired (Pass {p.repairAttempts + 1})</>
                    )}
                  </p>

                  {openFindings.length > 0 && (
                    <div className="card-body">
                      <strong>Still open ({openFindings.length})</strong>
                      <ul className="open-findings">
                        {openFindings.map((f) => (
                          <li key={f.selector + f.text}>
                            <code>{f.selector}</code> {f.text}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {Array.isArray(p.wcagCriteriaFixed) && p.wcagCriteriaFixed.length > 0 && (
                    <div className="decision-row">
                      {p.wcagCriteriaFixed.map((wcag: string) => (
                        <span key={wcag} className="status-chip cobalt on-tint">
                          {wcag}
                        </span>
                      ))}
                    </div>
                  )}

                  {(onExportHtml || onExportJson || onCopyMarkdown) && (
                    <div className="card-actions">
                      {onExportHtml && (
                        <button type="button" className="btn-secondary" onClick={onExportHtml}>
                          <Download size={13} aria-hidden="true" />
                          <span>Export HTML Report</span>
                        </button>
                      )}
                      {onExportJson && (
                        <button type="button" className="btn-secondary" onClick={onExportJson}>
                          <Download size={13} aria-hidden="true" />
                          <span>Export JSON</span>
                        </button>
                      )}
                      {onCopyMarkdown && (
                        <button type="button" className="btn-secondary" onClick={handleCopyMd}>
                          {mdCopied ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}
                          <span>{mdCopied ? "Markdown Copied!" : "Copy Markdown"}</span>
                        </button>
                      )}
                    </div>
                  )}
                </article>
              );
            }

            if (item.component === "PatchDiffCard") {
              return (
                <article key={item.id} className="a2ui-card patch-card">
                  <div className="card-top-row">
                    <span className="status-chip success">
                      <Code2 size={13} aria-hidden="true" />
                      GEMINI PATCH
                    </span>
                    <span className={`status-chip ${p.selfCheckPassed ? "success" : "amber"}`}>
                      {p.selfCheckPassed ? "✓ 0 JS Errors" : "Check Warning"}
                    </span>
                  </div>
                  <h3 className="card-title">{p.summary}</h3>
                  <p className="card-body">{p.expectedImpact}</p>

                  <pre className="code-preview" tabIndex={0} aria-label="Injected CSS and JS preview">
                    {formatReadableCss(p.cssPatch || "").slice(0, 320)}
                    {(p.cssPatch || "").length > 320 ? "\n/* … */" : ""}
                  </pre>

                  <div className="card-actions">
                    <button
                      type="button"
                      className={p.patchEnabled ? "btn-emerald" : "btn-secondary"}
                      aria-pressed={Boolean(p.patchEnabled)}
                      onClick={() => onAction("toggle_patch", { enabled: !p.patchEnabled })}
                    >
                      <Power size={14} aria-hidden="true" />
                      <span>{p.patchEnabled ? "Live Patch: ON" : "Live Patch: OFF"}</span>
                    </button>

                    <button type="button" className="btn-secondary" onClick={onOpenPRDialog}>
                      <GitPullRequest size={14} aria-hidden="true" />
                      <span>Source Diff &amp; GitHub PR</span>
                    </button>
                  </div>
                </article>
              );
            }

            if (item.component === "BarrierDiagnosisCard") {
              return (
                <article key={item.id} className="a2ui-card barrier-card">
                  <div className="card-top-row">
                    <span className="status-chip danger">
                      <XCircle size={12} aria-hidden="true" />
                      {p.wcagCriterion}
                    </span>
                    <span className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                      {p.selector}
                    </span>
                  </div>
                  <h3 className="card-title">{p.title}</h3>
                  <p className="card-body">{p.explanation}</p>
                  <div className="card-actions">
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() =>
                        onAction("highlight_selector", {
                          selector: p.selector,
                          label: p.fixLabel || p.title,
                        })
                      }
                    >
                      <Crosshair size={13} aria-hidden="true" />
                      <span>Highlight on Stage</span>
                    </button>
                    <span className="status-chip success">{p.fixLabel}</span>
                  </div>
                </article>
              );
            }

            if (item.component === "CodePRCard") {
              return (
                <article key={item.id} className="a2ui-card">
                  <div className="card-top-row">
                    <span className="status-chip cobalt">
                      <GitPullRequest size={13} aria-hidden="true" />
                      NEXT STEP · CODE PR
                    </span>
                  </div>
                  <h3 className="card-title">{p.prTitle}</h3>
                  <p className="card-body">
                    Turn this verified live DOM fix into a clean unified <code>git diff</code> or open a Pull Request
                    directly on GitHub.
                  </p>
                  <div className="card-actions">
                    <button type="button" className="btn-emerald" onClick={onOpenPRDialog}>
                      <GitPullRequest size={14} aria-hidden="true" />
                      <span>Generate Source PR</span>
                    </button>
                    {p.prUrl && (
                      <a
                        href={p.prUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="btn-secondary"
                        style={{ textDecoration: "none" }}
                      >
                        <ExternalLink size={14} aria-hidden="true" />
                        <span>View PR</span>
                      </a>
                    )}
                  </div>
                </article>
              );
            }

            if (item.component === "PersonaMonologueCard") {
              const d = p.decision;
              const isAfter = p.phase === "after";
              const hasFrame = Boolean(stepFrames?.[p.stepId]);
              const isScrubbed = scrubStepId === p.stepId;
              const canSpeak = p.hasAudio || (Boolean(p.monologue) && "speechSynthesis" in window);
              return (
                <article
                  key={item.id}
                  className={`a2ui-card ${hasFrame ? "scrubbable" : ""} ${isScrubbed ? "scrub-active" : ""}`}
                >
                  <div className="card-top-row">
                    <span className={`status-chip ${isAfter ? "success" : "cobalt"}`}>
                      {isAfter ? "AFTER" : "BEFORE"} · STEP {p.stepNumber}
                    </span>
                    <span className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                      {p.actionSummary}
                    </span>
                  </div>
                  <p className="card-body" style={{ color: "var(--text-primary)", fontWeight: 500 }}>
                    “{p.monologue}”
                  </p>
                  {p.targetSlip && (
                    <p className="card-body" style={{ color: "var(--accent-danger)", fontSize: 12 }}>
                      ⚠ {p.targetSlip}
                    </p>
                  )}

                  {d && (
                    <div className="decision-row" aria-label="Gemini Decision 2 telemetry">
                      <span className="status-chip amber">Decision 2 · {d.latency_ms}ms</span>
                      {d.primary_barrier_type && d.primary_barrier_type !== "none" && (
                        <span className="status-chip danger">
                          {d.primary_barrier_type.replaceAll("_", " ")} ({Math.round((d.barrier_severity / 3) * 100)}%)
                        </span>
                      )}
                      {d.is_focus_trapped >= 0.6 && (
                        <span className="status-chip danger">
                          Focus Trap {Math.round(d.is_focus_trapped * 100)}%
                        </span>
                      )}
                      {d.goal_completed >= 0.7 && (
                        <span className="status-chip success">
                          Goal {Math.round(d.goal_completed * 100)}%
                        </span>
                      )}
                    </div>
                  )}

                  {(canSpeak || hasFrame) && (
                    <div className="card-actions">
                      {hasFrame && onSelectStep && (
                        <button
                          type="button"
                          className={isScrubbed ? "btn-emerald" : "btn-secondary"}
                          aria-pressed={isScrubbed}
                          onClick={() => onSelectStep(isScrubbed ? null : p.stepId)}
                        >
                          <Eye size={13} aria-hidden="true" />
                          <span>{isScrubbed ? "Viewing Step" : "Inspect Frame"}</span>
                        </button>
                      )}
                      {canSpeak && (
                        <button
                          type="button"
                          className="btn-secondary"
                          onClick={() => onReplayAudio(p.stepId)}
                        >
                          <Volume2 size={13} aria-hidden="true" />
                          <span>Replay Voice</span>
                        </button>
                      )}
                    </div>
                  )}
                </article>
              );
            }

            return null;
          })
        )}
      </div>
    </aside>
  );
}
