import { Crosshair, Play } from "lucide-react";
import type { A2UIComponent } from "../types";
import { describeScanShown, type ScanShown } from "../utils/scanShown";

interface FindingItem {
  selector: string;
  text: string;
  detail: string;
}

interface ScanSummaryCardProps {
  card: A2UIComponent;
  isRunning: boolean;
  isScanning: boolean;
  scanShown: ScanShown | null;
  onStartAudit: () => void;
  onQuickScan?: () => void;
  onShowAll: () => void;
}

/** The first card of a Quick Scan: how much it found, and the way to a repair. */
export function ScanSummaryCard({ card, isRunning, isScanning, scanShown, onStartAudit, onQuickScan, onShowAll }: ScanSummaryCardProps) {
  const p = card.props;
  const levels = (p.byLevel as Record<string, number>) || {};
  const total = Number(p.totalIssues || 0);
  const kinds = Number(p.kindsCount || 0);
  const notListed = Number(p.notListed || 0);
  const noFocus = Number(p.invisibleFocusCount || 0);
  const skipped = Number(p.skippedClickablesCount || 0);
  return (
    <article className={`a2ui-card ${total === 0 ? "proof-pass" : ""}`}>
      <div className="card-top-row">
        <span className={`status-chip ${total === 0 ? "success" : "cobalt"}`}>QUICK SCAN · NO AI</span>
        <span className="mono scan-muted">{(Number(p.durationMs || 0) / 1000).toFixed(1)} s</span>
      </div>
      <h3 className="card-title">
        {total === 0 ? "No findings" : `${total} ${total === 1 ? "finding" : "findings"}, ${kinds} ${kinds === 1 ? "kind" : "kinds"} of problem`}
      </h3>
      {total === 0 ? (
        <p className="card-body">Automatic checks find only a part of all problems. Test the page with people too.</p>
      ) : (
        <div className="decision-row">
          {Object.entries(levels)
            .filter(([, count]) => count > 0)
            .map(([level, count]) => (
              <span key={level} className={`status-chip ${level === "A" ? "danger" : "amber"}`}>
                Level {level}: {count}
              </span>
            ))}
        </div>
      )}
      {notListed > 0 && <p className="card-body">The page has {notListed} more like these. The cards list the first 8 of each kind.</p>}
      <p className="card-body">
        Tab key, {String(p.tabStopsVisited ?? 0)} presses: {p.focusTrapDetected ? "it gets stuck" : "not stuck"}
        {noFocus > 0 && ` · focus not visible in ${noFocus} ${noFocus === 1 ? "place" : "places"}`}
        {skipped > 0 && ` · ${skipped} ${skipped === 1 ? "control" : "controls"} skipped`}
      </p>
      <div className="card-actions">
        <button type="button" className="btn-emerald" disabled={isRunning} onClick={onStartAudit}>
          <Play size={13} aria-hidden="true" />
          <span>{total === 0 ? "Run the audit" : "Let Gemini repair these"}</span>
        </button>
        {onQuickScan && (
          <button type="button" className="btn-secondary" disabled={isRunning} aria-disabled={isScanning} onClick={onQuickScan}>
            {isScanning ? "Scanning…" : "Scan again"}
          </button>
        )}
      </div>
      {total > 0 && <p className="card-body">Gemini tries your task first. Then it repairs the page and tries again.</p>}
      {scanShown?.kind && (
        <button type="button" className="btn-secondary scan-show-all" onClick={onShowAll}>
          Show all boxes on the page
        </button>
      )}
    </article>
  );
}

interface FindingGroupCardProps {
  card: A2UIComponent;
  scanShown: ScanShown | null;
  onShow: (kind: string | null) => void;
}

/** One kind of problem, with the number that its boxes have on the live page. */
export function FindingGroupCard({ card, scanShown, onShow }: FindingGroupCardProps) {
  const p = card.props;
  const items = (p.items as FindingItem[]) || [];
  const pressed = scanShown?.kind === p.kind;
  const list = (
    <ul className="open-findings">
      {items.map((item, i) => (
        <li key={`${item.selector}-${i}`}>
          {item.text && <strong>{item.text.length >= 60 ? `${item.text}…` : item.text} </strong>}
          <code>{item.selector}</code>
          <br />
          {item.detail}
        </li>
      ))}
    </ul>
  );
  return (
    <article className="a2ui-card barrier-card">
      <div className="scan-card-head">
        {p.onPage && (
          <span className="scan-number">
            <span className="visually-hidden">Box </span>
            {p.number}
          </span>
        )}
        <h3 className="card-title">{p.title}</h3>
      </div>
      <p className="card-body">
        WCAG {p.wcagCriterion}. {p.rule}
        {p.repairNote && ` ${p.repairNote}.`}
      </p>
      {!p.onPage ? null : items.length === 1 ? (
        <div className="card-body">{list}</div>
      ) : (
        <details className="card-body scan-list">
          <summary>{p.total > items.length ? `First ${items.length} elements` : `${items.length} elements`}</summary>
          {list}
        </details>
      )}
      {p.onPage && (
        <div className="card-actions">
          <button
            type="button"
            className={pressed ? "btn-emerald" : "btn-secondary"}
            aria-pressed={pressed}
            aria-label={`Show on the page: ${p.title}`}
            onClick={() => onShow(pressed ? null : p.kind)}
          >
            <Crosshair size={13} aria-hidden="true" />
            <span>Show on the page</span>
          </button>
        </div>
      )}
      {pressed && scanShown && <p className="card-body">{describeScanShown(scanShown)}</p>}
    </article>
  );
}
