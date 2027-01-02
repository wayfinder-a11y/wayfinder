import { ExternalLink, Lock, Trash2 } from "lucide-react";
import type { VCSConnectionDTO } from "../../types";

interface ProviderCardProps {
  conn: VCSConnectionDTO;
  onTest: () => void;
  onDelete: () => void;
}

export function ProviderCard({ conn, onTest, onDelete }: ProviderCardProps) {
  const modeLabel =
    conn.auth_mode === "github_app"
      ? conn.repo_selection === "selected"
        ? "GitHub App · Selected Repos"
        : "GitHub App"
      : conn.auth_mode === "oauth"
        ? "Connected account, encrypted"
        : "Encrypted token";

  return (
    <article className="promo-card">
      <div className="card-top-row">
        <span className="status-chip cobalt">{conn.provider.toUpperCase()}</span>
        <span className="status-chip success">
          <Lock size={11} aria-hidden="true" />
          {modeLabel}
        </span>
      </div>
      <h3>{conn.label}</h3>
      <p className="mono" style={{ fontSize: 12 }}>
        @{conn.account_handle || "verified"}
        {conn.base_url ? ` · ${conn.base_url}` : ""}
      </p>
      <div className="cabinet-card-actions">
        <button type="button" className="btn-secondary" onClick={onTest}>
          <span>Test Connection{" "}<span className="visually-hidden">{conn.label}</span></span>
        </button>
        {conn.manage_url && (
          <a
            href={conn.manage_url}
            target="_blank"
            rel="noreferrer"
            className="btn-secondary"
            style={{ textDecoration: "none" }}
          >
            <ExternalLink size={13} aria-hidden="true" />
            <span>Select Repos</span>
          </a>
        )}
        <button
          type="button"
          className="icon-btn"
          aria-label={`Disconnect ${conn.label}`}
          onClick={onDelete}
        >
          <Trash2 size={14} aria-hidden="true" />
        </button>
      </div>
    </article>
  );
}
