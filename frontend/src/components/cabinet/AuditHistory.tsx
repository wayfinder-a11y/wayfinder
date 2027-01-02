import { ArrowRight, Trash2 } from "lucide-react";
import { lensName } from "../../lib/lensNames";
import type { SavedAuditDTO } from "../../types";
import { auditDate, auditResult, shownPage } from "../../utils/auditHistory";

interface AuditHistoryProps {
  audits: SavedAuditDTO[];
  onOpen: (audit: SavedAuditDTO) => void;
  onDelete: (audit: SavedAuditDTO) => void;
}

export function AuditHistory({ audits, onOpen, onDelete }: AuditHistoryProps) {
  if (audits.length === 0) {
    return (
      <article className="promo-card" style={{ alignItems: "flex-start" }}>
        <h3>No audits yet</h3>
        <p>Start an audit in the studio. It also continues when you close the page, and its result appears here.</p>
      </article>
    );
  }
  return (
    <ul className="audit-list">
      {audits.map((audit) => {
        const name = `${shownPage(audit.target_url)}, ${lensName(audit.persona)}, ${auditDate(audit.created_at)}`;
        return (
          <li key={audit.id} className="audit-row">
            <div className="audit-row-text">
              <strong>{shownPage(audit.target_url)}</strong>
              <span>
                {lensName(audit.persona)} · {audit.device === "mobile" ? "Mobile" : "Desktop"} · {auditDate(audit.created_at)}
              </span>
              <span>
                {auditResult(audit)}
                {audit.before_issues_count !== null && ` · Findings ${audit.before_issues_count} → ${audit.after_issues_count ?? 0}`}
              </span>
            </div>
            <div className="audit-row-actions">
              <a
                href={`/studio?audit=${audit.id}`}
                className="btn-secondary"
                onClick={(e) => {
                  e.preventDefault();
                  onOpen(audit);
                }}
              >
                <span>
                  Open<span className="visually-hidden"> the audit: {name}</span>
                </span>
                <ArrowRight size={14} aria-hidden="true" />
              </a>
              <button type="button" className="icon-btn" aria-label={`Delete the audit: ${name}`} onClick={() => onDelete(audit)}>
                <Trash2 size={14} aria-hidden="true" />
              </button>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
