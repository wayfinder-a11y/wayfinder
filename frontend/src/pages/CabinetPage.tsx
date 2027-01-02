import { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  GitBranch,
  Globe,
  Lock,
  LogOut,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { AuthSecretsDialog } from "../components/AuthSecretsDialog";
import { ProviderCard } from "../components/cabinet/ProviderCard";
import { ProviderDialog } from "../components/cabinet/ProviderDialog";
import { SiteCard } from "../components/cabinet/SiteCard";
import { SiteDialog } from "../components/cabinet/SiteDialog";
import { SiteFooter } from "../components/SiteFooter";
import type { RoutePath } from "../components/StudioHeader";
import { useAuth } from "../hooks/useAuth";
import type {
  AuthConfig,
  SavedRunDTO,
  SavedSiteDTO,
  VCSConnectionDTO,
  VCSOAuthProvidersStatus,
} from "../types";
import { apiErrorText } from "../utils/apiError";

interface CabinetPageProps {
  onNavigate: (path: RoutePath, query?: string) => void;
  onOpenAuthModal: () => void;
}

const EMPTY_AUTH: AuthConfig = {
  headers: {},
  basic_username: "",
  basic_password: "",
  cookie_header: "",
  local_storage: {},
  session_storage: {},
  secrets: {},
};

export function CabinetPage({ onNavigate, onOpenAuthModal }: CabinetPageProps) {
  const { user, loading: authLoading, getIdToken, signInAsGuest, signOut } = useAuth();

  const [sites, setSites] = useState<SavedSiteDTO[]>([]);
  const [vcsList, setVcsList] = useState<VCSConnectionDTO[]>([]);
  const [oauthProviders, setOauthProviders] = useState<VCSOAuthProvidersStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expandedRuns, setExpandedRuns] = useState<Record<string, SavedRunDTO[]>>({});

  const [siteForm, setSiteForm] = useState<{ site: SavedSiteDTO | null } | null>(null);
  const [providerFormOpen, setProviderFormOpen] = useState(false);
  const sitesHeadingRef = useRef<HTMLHeadingElement | null>(null);
  const providersHeadingRef = useRef<HTMLHeadingElement | null>(null);

  // Encrypted Auth Vault dialog for a saved site
  const [authSite, setAuthSite] = useState<SavedSiteDTO | null>(null);

  const authFetch = useCallback(
    async (path: string, init: RequestInit = {}) => {
      const tok = await getIdToken();
      if (!tok) throw new Error("Please sign in first.");
      const resp = await fetch(path, {
        ...init,
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${tok}`,
          ...(init.headers || {}),
        },
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(apiErrorText(data, `Request failed (HTTP ${resp.status})`));
      return data;
    },
    [getIdToken],
  );

  const refreshAll = useCallback(async () => {
    if (!user) return;
    setBusy(true);
    setError(null);
    try {
      const [s, v] = await Promise.all([authFetch("/api/cabinet/sites"), authFetch("/api/cabinet/vcs")]);
      setSites(s);
      setVcsList(v);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cabinet.");
    } finally {
      setBusy(false);
    }
  }, [authFetch, user]);

  useEffect(() => {
    fetch("/api/cabinet/vcs/providers")
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d && d.github_app) setOauthProviders(d as VCSOAuthProvidersStatus);
      })
      .catch(() => {});

    const params = new URLSearchParams(window.location.search);
    const connected = params.get("vcs_connected");
    const vcsErr = params.get("vcs_error");
    if (connected) {
      setNotice(
        connected === "github"
          ? "GitHub App connected! Only the repositories you selected are shared with Wayfinder."
          : `Connected ${connected.toUpperCase()} via OAuth.`,
      );
      params.delete("vcs_connected");
      const next = params.toString();
      window.history.replaceState({}, "", `${window.location.pathname}${next ? `?${next}` : ""}`);
    } else if (vcsErr) {
      setError(vcsErr);
      params.delete("vcs_error");
      const next = params.toString();
      window.history.replaceState({}, "", `${window.location.pathname}${next ? `?${next}` : ""}`);
    }
  }, []);

  useEffect(() => {
    if (user) void refreshAll();
    else {
      setSites([]);
      setVcsList([]);
      setExpandedRuns({});
    }
  }, [refreshAll, user]);

  const showResult = (message: string) => {
    setError(null);
    setNotice(message);
    void refreshAll();
  };

  const deleteSite = async (site: SavedSiteDTO) => {
    if (!window.confirm(`Delete "${site.name}"? This also deletes its encrypted login data and its audit runs.`)) return;
    setError(null);
    try {
      await authFetch(`/api/cabinet/sites/${site.id}`, { method: "DELETE" });
      setNotice(`Removed "${site.name}".`);
      sitesHeadingRef.current?.focus(); // the button goes away with the card
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete website.");
    }
  };

  const saveEncryptedSiteAuth = async (cfg: AuthConfig | null) => {
    if (!authSite) return;
    setError(null);
    try {
      if (cfg === null) {
        await authFetch(`/api/cabinet/sites/${authSite.id}/auth`, { method: "DELETE" });
        setNotice(`Cleared encrypted credentials for "${authSite.name}".`);
      } else {
        await authFetch(`/api/cabinet/sites/${authSite.id}/auth`, {
          method: "PUT",
          body: JSON.stringify(cfg),
        });
        setNotice(`Encrypted & saved credentials for "${authSite.name}" via Cloud KMS.`);
      }
      setAuthSite(null);
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save encrypted credentials.");
    }
  };

  const toggleRuns = async (siteId: string) => {
    if (expandedRuns[siteId]) {
      setExpandedRuns((prev) => {
        const next = { ...prev };
        delete next[siteId];
        return next;
      });
      return;
    }
    try {
      const runs = await authFetch(`/api/cabinet/sites/${siteId}/runs`);
      setExpandedRuns((prev) => ({ ...prev, [siteId]: runs }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load run history.");
    }
  };

  const testVcs = async (conn: VCSConnectionDTO) => {
    try {
      const updated = (await authFetch(`/api/cabinet/vcs/${conn.id}/test`, { method: "POST" })) as VCSConnectionDTO;
      setNotice(`Verified ${updated.provider.toUpperCase()} connection @${updated.account_handle}.`);
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Token verification failed.");
    }
  };

  const deleteVcs = async (conn: VCSConnectionDTO) => {
    if (!window.confirm(`Disconnect "${conn.label}"? Wayfinder deletes its stored access.`)) return;
    setError(null);
    try {
      await authFetch(`/api/cabinet/vcs/${conn.id}`, { method: "DELETE" });
      setNotice(`Disconnected "${conn.label}".`);
      providersHeadingRef.current?.focus();
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove connection.");
    }
  };

  return (
    <div className="promo-page">
      <main id="main-stage" tabIndex={-1}>
        <section className="promo-subhero">
          <div className="promo-container">
            <div className="cabinet-head-row">
              <div>
                <span className="status-chip success promo-eyebrow">
                  <ShieldCheck size={12} aria-hidden="true" />
                  FIREBASE AUTH · CLOUD KMS ENVELOPE ENCRYPTION
                </span>
                <h1 className="promo-h1" style={{ fontSize: "clamp(28px, 4vw, 42px)" }}>
                  Private Accessibility Cabinet
                </h1>
                <p className="promo-lead" style={{ maxWidth: "66ch" }}>
                  Save staging &amp; production websites, store <strong>write-only Cloud KMS–encrypted</strong> auth
                  credentials, connect <strong>GitHub, GitLab, or Bitbucket</strong>, and track redacted audit runs.
                </p>
              </div>
              {user && (
                <div className="cabinet-user-box">
                  <div>
                    <span className="mono" style={{ fontSize: 12, color: "var(--text-muted)" }}>
                      {user.isAnonymous ? "GUEST DEMO SESSION" : "SIGNED IN"}
                    </span>
                    <div style={{ fontWeight: 700, fontSize: 13.5 }}>
                      {user.email || (user.isAnonymous ? `Guest (${user.uid.slice(0, 6)})` : user.displayName || user.uid.slice(0, 8))}
                    </div>
                  </div>
                  <button type="button" className="btn-secondary" onClick={() => void signOut()}>
                    <LogOut size={14} aria-hidden="true" />
                    <span>Sign Out</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </section>

        {!authLoading && !user && (
          <section className="promo-section promo-section-alt">
            <div className="promo-container">
              <h2 className="visually-hidden">Private Cabinet capabilities</h2>
              <div className="three-col-grid">
                <article className="promo-card">
                  <Globe size={22} className="cobalt-icon" aria-hidden="true" />
                  <h3>Saved Websites &amp; Profiles</h3>
                  <p>Store your URLs, default goal, Desktop or Mobile 390×844 viewport, and disability lens for 1-click audits.</p>
                </article>
                <article className="promo-card">
                  <Lock size={22} className="emerald-icon" aria-hidden="true" />
                  <h3>Write-Only Encrypted Auth</h3>
                  <p>Headers, Basic Auth, cookies, storage, and <code>{`{{SECRET}}`}</code> vault entries are AES-256-GCM encrypted with Cloud KMS &amp; never returned to the browser.</p>
                </article>
                <article className="promo-card">
                  <GitBranch size={22} className="amber-icon" aria-hidden="true" />
                  <h3>GitHub, GitLab &amp; Bitbucket</h3>
                  <p>Connect your source code accounts once and open verified accessibility Pull / Merge Requests straight from Studio.</p>
                </article>
              </div>

              <div className="promo-cta-row" style={{ marginTop: 22 }}>
                <button type="button" className="primary-cta promo-btn-lg" onClick={onOpenAuthModal}>
                  <Lock size={15} aria-hidden="true" />
                  <span>Sign In or Create Account</span>
                </button>
                <button
                  type="button"
                  className="btn-emerald promo-btn-lg"
                  onClick={() => void signInAsGuest().catch((e) => setError(String(e?.message || e)))}
                >
                  <Sparkles size={15} aria-hidden="true" />
                  <span>Use the Cabinet as a guest</span>
                </button>
              </div>
              {error && (
                <div className="alert-banner" role="alert" style={{ marginTop: 14 }}>
                  <span>{error}</span>
                </div>
              )}
            </div>
          </section>
        )}

        {user && (
          <>
            <section className="promo-section promo-section-alt">
              <div className="promo-container">
                {error && (
                  <div className="alert-banner" role="alert" style={{ marginBottom: 14 }}>
                    <span>{error}</span>
                  </div>
                )}
                <div role="status">
                  {notice && (
                    <div className="alert-banner" style={{ marginBottom: 14, borderColor: "var(--accent-emerald)", background: "var(--accent-emerald-tint)" }}>
                      <CheckCircle2 size={15} aria-hidden="true" style={{ color: "var(--accent-emerald)" }} />
                      <span>{notice}</span>
                    </div>
                  )}
                </div>

                <div className="cabinet-section-bar">
                  <div>
                    <h2 ref={sitesHeadingRef} tabIndex={-1}>Saved Websites ({sites.length})</h2>
                    <p>Launch any saved app straight into Studio with its encrypted auth decrypted in RAM only.</p>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button type="button" className="btn-secondary" aria-disabled={busy || undefined} onClick={() => !busy && void refreshAll()}>
                      <RefreshCw size={14} aria-hidden="true" />
                      <span>Refresh</span>
                    </button>
                    <button type="button" className="primary-cta" onClick={() => setSiteForm({ site: null })}>
                      <Plus size={14} aria-hidden="true" />
                      <span>Add Website</span>
                    </button>
                  </div>
                </div>

                {sites.length === 0 ? (
                  <article className="promo-card" style={{ alignItems: "flex-start" }}>
                    <h3>No saved websites yet</h3>
                    <p>Add a staging URL, client portal, or public site to store its encrypted credentials and link a repository.</p>
                    <button type="button" className="primary-cta" onClick={() => setSiteForm({ site: null })}>
                      <Plus size={14} aria-hidden="true" />
                      <span>Save Your First Website</span>
                    </button>
                  </article>
                ) : (
                  <div className="two-col-grid">
                    {sites.map((site) => (
                      <SiteCard
                        key={site.id}
                        site={site}
                        runs={expandedRuns[site.id]}
                        onOpen={() => onNavigate("/studio", `?siteId=${site.id}`)}
                        onEditAuth={() => setAuthSite(site)}
                        onEdit={() => setSiteForm({ site })}
                        onToggleRuns={() => void toggleRuns(site.id)}
                        onDelete={() => void deleteSite(site)}
                      />
                    ))}
                  </div>
                )}
              </div>
            </section>

            {/* Connected Source Code Systems */}
            <section className="promo-section">
              <div className="promo-container">
                <div className="cabinet-section-bar">
                  <div>
                    <h2 ref={providersHeadingRef} tabIndex={-1}>Connected Source Code Systems ({vcsList.length})</h2>
                    <p>Connect GitHub, GitLab (SaaS or self-hosted), or Bitbucket Cloud to open PRs/MRs without pasting tokens again.</p>
                  </div>
                  <button
                    type="button"
                    className="btn-emerald"
                    onClick={() => setProviderFormOpen(true)}
                  >
                    <GitBranch size={14} aria-hidden="true" />
                    <span>Connect Provider</span>
                  </button>
                </div>

                {vcsList.length === 0 ? (
                  <article className="promo-card" style={{ alignItems: "flex-start" }}>
                    <h3>No repositories connected yet</h3>
                    <p>Connect via <strong>GitHub App (select only specific repos)</strong>, GitLab OAuth, or paste a Fine-Grained PAT / App Password (encrypted via Cloud KMS).</p>
                  </article>
                ) : (
                  <div className="three-col-grid">
                    {vcsList.map((conn) => (
                      <ProviderCard
                        key={conn.id}
                        conn={conn}
                        onTest={() => void testVcs(conn)}
                        onDelete={() => void deleteVcs(conn)}
                      />
                    ))}
                  </div>
                )}
              </div>
            </section>
          </>
        )}
      </main>

      {siteForm && (
        <SiteDialog
          site={siteForm.site}
          vcsList={vcsList}
          authFetch={authFetch}
          onClose={() => setSiteForm(null)}
          onSaved={showResult}
        />
      )}

      {providerFormOpen && (
        <ProviderDialog
          oauthProviders={oauthProviders}
          authFetch={authFetch}
          onClose={() => setProviderFormOpen(false)}
          onConnected={showResult}
        />
      )}

      {/* Write-Only Encrypted Auth Vault Dialog for a Saved Site */}
      <AuthSecretsDialog
        open={Boolean(authSite)}
        onClose={() => setAuthSite(null)}
        value={EMPTY_AUTH}
        onSave={(cfg) => void saveEncryptedSiteAuth(cfg)}
        writeOnly
      />

      <SiteFooter onNavigate={onNavigate} />
    </div>
  );
}
