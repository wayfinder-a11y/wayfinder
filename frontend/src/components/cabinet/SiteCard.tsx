import { ArrowRight, GitBranch, History, KeyRound, Lock, Monitor, Smartphone, Trash2 } from "lucide-react";
import { lensName } from "../../lib/lensNames";
import type { SavedRunDTO, SavedSiteDTO } from "../../types";

interface SiteCardProps {
  site: SavedSiteDTO;
  /** The audit runs when the list is open, or undefined. */
  runs?: SavedRunDTO[];
  onOpen: () => void;
  onEditAuth: () => void;
  onEdit: () => void;
  onToggleRuns: () => void;
  onDelete: () => void;
}

export function SiteCard({ site, runs, onOpen, onEditAuth, onEdit, onToggleRuns, onDelete }: SiteCardProps) {
  return (
    <article className="promo-card">
      <div className="card-top-row">
        <span className="status-chip cobalt">
          {site.default_device === "mobile" ? <Smartphone size={11} aria-hidden="true" /> : <Monitor size={11} aria-hidden="true" />}
          {site.default_device === "mobile" ? "Mobile 390px" : "Desktop"}
        </span>
        {site.has_auth ? (
          <span className="status-chip success">
            <Lock size={11} aria-hidden="true" />
            {site.auth_summary || "Encrypted login"}
          </span>
        ) : (
          <span className="status-chip amber">No login data</span>
        )}
      </div>
      <h3>{site.name}</h3>
      <p className="mono" style={{ fontSize: 12, wordBreak: "break-all" }}>{site.url}</p>
      {site.repo_full_name && (
        <p style={{ fontSize: 12 }}>
          <GitBranch size={12} aria-hidden="true" style={{ verticalAlign: "middle", marginRight: 4 }} />
          <code>{site.repo_full_name}</code> ({site.repo_branch})
        </p>
      )}
      {site.last_before_issues !== null && (
        <p className="mono" style={{ fontSize: 12, color: "var(--accent-emerald)" }}>
          Last run: {site.last_status} · findings {site.last_before_issues} → {site.last_after_issues ?? 0}
        </p>
      )}
      <div className="cabinet-card-actions">
        <a
          href={`/studio?siteId=${site.id}`}
          className="primary-cta"
          style={{ textDecoration: "none" }}
          onClick={(e) => {
            e.preventDefault();
            onOpen();
          }}
        >
          <span>Open in Studio<span className="visually-hidden">: {site.name}</span></span>
          <ArrowRight size={14} aria-hidden="true" />
        </a>
        <button type="button" className="btn-secondary" onClick={onEditAuth}>
          <KeyRound size={13} aria-hidden="true" />
          <span>Login data{" "}<span className="visually-hidden">for {site.name}</span></span>
        </button>
        <button type="button" className="btn-secondary" onClick={onEdit}>
          <span>Edit{" "}<span className="visually-hidden">{site.name}</span></span>
        </button>
        <button type="button" className="btn-secondary" aria-expanded={Boolean(runs)} onClick={onToggleRuns}>
          <History size={13} aria-hidden="true" />
          <span>Results{" "}<span className="visually-hidden">of {site.name}</span></span>
        </button>
        <button
          type="button"
          className="icon-btn"
          aria-label={`Delete ${site.name}`}
          onClick={onDelete}
        >
          <Trash2 size={14} aria-hidden="true" />
        </button>
      </div>

      {runs && (
        <div className="cabinet-runs-box">
          {runs.length === 0 ? (
            <span style={{ fontSize: 12, color: "var(--text-muted)" }}>No audits yet.</span>
          ) : (
            runs.map((r) => (
              <div key={r.id} className="cabinet-run-row">
                <span className="mono">{lensName(r.persona)} · {r.device === "mobile" ? "Mobile" : "Desktop"}</span>
                <span>{r.before_status} → <strong>{r.after_status}</strong></span>
                <span className="mono">Findings {r.before_issues_count} → {r.after_issues_count}</span>
              </div>
            ))
          )}
        </div>
      )}
    </article>
  );
}
