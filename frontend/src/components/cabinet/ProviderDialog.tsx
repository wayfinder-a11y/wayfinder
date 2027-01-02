import { useId, useRef, useState } from "react";
import { ExternalLink, GitBranch, ShieldCheck, X } from "lucide-react";
import type { VCSConnectionDTO, VCSOAuthProvidersStatus, VCSProviderType } from "../../types";
import { useModalDialog } from "./useModalDialog";

interface ProviderDialogProps {
  oauthProviders: VCSOAuthProvidersStatus | null;
  authFetch: (path: string, init?: RequestInit) => Promise<any>;
  onClose: () => void;
  onConnected: (message: string) => void;
}

/** Connects a GitHub, GitLab, or Bitbucket account. Render it only while it is open, so that a token never stays in memory. */
export function ProviderDialog({ oauthProviders, authFetch, onClose, onConnected }: ProviderDialogProps) {
  const [provider, setProvider] = useState<VCSProviderType>("github");
  const [label, setLabel] = useState("");
  const [token, setToken] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [username, setUsername] = useState("");
  const [oauthBusy, setOauthBusy] = useState<"github" | "gitlab" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  useModalDialog(dialogRef, true);

  const startOAuthConnect = async (target: "github" | "gitlab") => {
    setError(null);
    setOauthBusy(target);
    try {
      const payload =
        target === "gitlab"
          ? { label: label.trim(), base_url: baseUrl.trim() || "https://gitlab.com" }
          : { label: label.trim() };
      const data = await authFetch(`/api/cabinet/vcs/${target}/start`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (!data?.authorize_url) {
        throw new Error(`Could not start ${target} OAuth flow.`);
      }
      window.location.assign(String(data.authorize_url));
    } catch (err) {
      setError(err instanceof Error ? err.message : `Could not start ${target} OAuth.`);
      setOauthBusy(null);
    }
  };

  const connect = async (e: React.FormEvent) => {
    e.preventDefault();
    if (saving) return;
    setError(null);
    setSaving(true);
    try {
      const created = (await authFetch("/api/cabinet/vcs", {
        method: "POST",
        body: JSON.stringify({
          provider,
          label: label.trim() || `${provider.toUpperCase()} Account`,
          token: token.trim(),
          base_url: baseUrl.trim(),
          username: username.trim(),
        }),
      })) as VCSConnectionDTO;
      dialogRef.current?.close();
      onConnected(`Connected ${created.provider.toUpperCase()} account @${created.account_handle} (token encrypted with Cloud KMS).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not connect source code provider.");
      setSaving(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      className="pr-dialog auth-dialog"
      aria-labelledby={titleId}
      {...({ closedby: "any" } as Record<string, string>)}
      onClose={(e) => {
        e.currentTarget.returnValue = "";
        onClose();
      }}
    >
      <div className="dialog-head">
        <h2 id={titleId}>Connect a code repository</h2>
        <button type="button" className="icon-btn" aria-label="Close the repository dialog" onClick={() => dialogRef.current?.close()}>
          <X size={16} aria-hidden="true" />
        </button>
      </div>
      <form className="dialog-body" onSubmit={(e) => void connect(e)}>
        <div className="vcs-oauth-box">
          <div className="vcs-oauth-head">
            <strong>Connect with your account (recommended)</strong>
            <span className="status-chip success">You select the repositories</span>
          </div>
          <p className="card-body">
            With the GitHub App you select the repositories that Wayfinder can use. Each access token works for one hour, and you do not copy a token.
          </p>
          <div className="vcs-oauth-actions">
            <button
              type="button"
              className="btn-emerald"
              disabled={!oauthProviders?.github_app.enabled || oauthBusy !== null}
              onClick={() => void startOAuthConnect("github")}
            >
              <GitBranch size={14} aria-hidden="true" />
              <span>{oauthBusy === "github" ? "GitHub opens…" : "Connect GitHub"}</span>
            </button>
            <button
              type="button"
              className="btn-secondary"
              disabled={!oauthProviders?.gitlab_oauth.enabled || oauthBusy !== null}
              onClick={() => void startOAuthConnect("gitlab")}
            >
              <ExternalLink size={14} aria-hidden="true" />
              <span>{oauthBusy === "gitlab" ? "GitLab opens…" : "Connect GitLab"}</span>
            </button>
          </div>
          {import.meta.env.DEV && (!oauthProviders?.github_app.enabled || !oauthProviders?.gitlab_oauth.enabled) && (
            <details className="vcs-setup-details">
              <summary>Admin setup: enable 1-click OAuth on this server</summary>
              <p className="card-body" style={{ marginTop: 6 }}>
                GitHub App Callback &amp; Setup URL:{" "}
                <code className="mono">{oauthProviders?.github_app.callback_url || `${window.location.origin}/api/cabinet/vcs/github/callback`}</code>
              </p>
              <p className="card-body" style={{ marginTop: 4 }}>
                Set <code className="mono">GITHUB_APP_ID</code>, <code className="mono">GITHUB_APP_SLUG</code>,{" "}
                <code className="mono">GITHUB_APP_CLIENT_ID</code>, <code className="mono">GITHUB_APP_CLIENT_SECRET</code>, and{" "}
                <code className="mono">GITHUB_APP_PRIVATE_KEY</code> (or <code className="mono">GITLAB_OAUTH_CLIENT_ID</code> /{" "}
                <code className="mono">GITLAB_OAUTH_CLIENT_SECRET</code>) on the server.
              </p>
            </details>
          )}
        </div>

        <div className="vcs-divider" role="separator">
          <span>Or use an access token</span>
        </div>

        <div className="auth-sec-banner">
          <ShieldCheck size={16} aria-hidden="true" style={{ color: "var(--accent-emerald)", flexShrink: 0 }} />
          <span>Wayfinder tests your token, and saves it encrypted with Cloud KMS. The server never sends it back to your browser.</span>
        </div>
        <div className="dialog-form-grid">
          <div className="form-field">
            <label htmlFor="vcs-provider">Provider</label>
            <select id="vcs-provider" className="studio-input" value={provider} onChange={(e) => setProvider(e.target.value as VCSProviderType)}>
              <option value="github">GitHub</option>
              <option value="gitlab">GitLab (gitlab.com or your own server)</option>
              <option value="bitbucket">Bitbucket Cloud</option>
            </select>
          </div>
          <div className="form-field">
            <label htmlFor="vcs-label">Name of this connection</label>
            <input id="vcs-label" className="studio-input" required value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Work GitHub" />
          </div>
        </div>
        {provider === "gitlab" && (
          <div className="form-field">
            <label htmlFor="vcs-base-url">Address of your GitLab server (empty means https://gitlab.com)</label>
            <input id="vcs-base-url" className="studio-input" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="https://gitlab.company.com" />
          </div>
        )}
        {provider === "bitbucket" && (
          <div className="form-field">
            <label htmlFor="vcs-username">Bitbucket user name</label>
            <input id="vcs-username" className="studio-input" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="your-bitbucket-username" />
          </div>
        )}
        <div className="form-field">
          <label htmlFor="vcs-token">Access token or app password</label>
          <input id="vcs-token" type="password" className="studio-input" required autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} placeholder="Must permit changes and pull requests" />
        </div>
        {error && (
          <div className="alert-banner" role="alert">
            <span>{error}</span>
          </div>
        )}
        <div className="wcag-dialog-footer">
          <button type="button" className="btn-secondary" onClick={() => dialogRef.current?.close()}>Cancel</button>
          <button type="submit" className="btn-emerald" aria-disabled={saving || undefined}>Test and save</button>
        </div>
      </form>
    </dialog>
  );
}
