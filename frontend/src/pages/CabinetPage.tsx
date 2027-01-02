import { useCallback, useEffect, useId, useRef, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  GitBranch,
  Globe,
  History,
  KeyRound,
  Lock,
  LogOut,
  Monitor,
  Plus,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import { AuthSecretsDialog } from "../components/AuthSecretsDialog";
import { SiteFooter } from "../components/SiteFooter";
import type { RoutePath } from "../components/StudioHeader";
import { useAuth } from "../hooks/useAuth";
import type {
  AuthConfig,
  DeviceProfile,
  PersonaId,
  SavedRunDTO,
  SavedSiteDTO,
  VCSConnectionDTO,
  VCSOAuthProvidersStatus,
  VCSProviderType,
  VCSRepoItem,
} from "../types";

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

const PERSONA_OPTIONS: { id: PersonaId; label: string }[] = [
  { id: "color_blind", label: "Color Blindness" },
  { id: "screen_reader", label: "Screen Reader" },
  { id: "low_vision", label: "Low Vision" },
  { id: "tunnel_vision", label: "Tunnel Vision" },
  { id: "magnifier_reflow", label: "200% Magnifier & Reflow" },
  { id: "deaf_hard_of_hearing", label: "Deaf / Hard of Hearing" },
  { id: "motor_tremor", label: "Motor Tremor" },
  { id: "switch_access", label: "Switch Access" },
  { id: "voice_control", label: "Voice Control" },
  { id: "cognitive_dyslexia", label: "Cognitive & Dyslexia" },
  { id: "photosensitive_epilepsy", label: "Photosensitive Epilepsy" },
  { id: "vestibular_motion", label: "Vestibular & Motion" },
];

function useModalDialog(ref: React.RefObject<HTMLDialogElement | null>, open: boolean) {
  useEffect(() => {
    const dlg = ref.current;
    if (!dlg) return;
    if (open && !dlg.open) dlg.showModal();
    else if (!open && dlg.open) dlg.close();
  }, [ref, open]);

  useEffect(() => {
    const dlg = ref.current;
    if (!dlg || "closedBy" in HTMLDialogElement.prototype) return;
    const outside = (e: PointerEvent) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    let pressedOutside = false;
    const onDown = (e: PointerEvent) => {
      pressedOutside = outside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && outside(e)) dlg.close();
    };
    dlg.addEventListener("pointerdown", onDown);
    dlg.addEventListener("pointerup", onUp);
    return () => {
      dlg.removeEventListener("pointerdown", onDown);
      dlg.removeEventListener("pointerup", onUp);
    };
  }, [ref]);
}

export function CabinetPage({ onNavigate, onOpenAuthModal }: CabinetPageProps) {
  const { user, loading: authLoading, getIdToken, signInAsGuest, signOut } = useAuth();

  const [sites, setSites] = useState<SavedSiteDTO[]>([]);
  const [vcsList, setVcsList] = useState<VCSConnectionDTO[]>([]);
  const [oauthProviders, setOauthProviders] = useState<VCSOAuthProvidersStatus | null>(null);
  const [oauthBusy, setOauthBusy] = useState<"github" | "gitlab" | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expandedRuns, setExpandedRuns] = useState<Record<string, SavedRunDTO[]>>({});

  // Add/Edit Site dialog
  const [siteModalOpen, setSiteModalOpen] = useState(false);
  const [editingSite, setEditingSite] = useState<SavedSiteDTO | null>(null);
  const [siteName, setSiteName] = useState("");
  const [siteUrl, setSiteUrl] = useState("");
  const [siteGoal, setSiteGoal] = useState("");
  const [siteDevice, setSiteDevice] = useState<DeviceProfile>("desktop");
  const [sitePersona, setSitePersona] = useState<PersonaId>("color_blind");
  const [siteVcsId, setSiteVcsId] = useState("");
  const [siteRepo, setSiteRepo] = useState("");
  const [siteBranch, setSiteBranch] = useState("main");
  const [siteFilePath, setSiteFilePath] = useState("");
  const [availableRepos, setAvailableRepos] = useState<VCSRepoItem[]>([]);
  const siteDialogRef = useRef<HTMLDialogElement | null>(null);
  const siteTitleId = useId();
  useModalDialog(siteDialogRef, siteModalOpen);

  // Encrypted Auth Vault dialog for a saved site
  const [authSite, setAuthSite] = useState<SavedSiteDTO | null>(null);

  // Add VCS Connection dialog
  const [vcsModalOpen, setVcsModalOpen] = useState(false);
  const [vcsProvider, setVcsProvider] = useState<VCSProviderType>("github");
  const [vcsLabel, setVcsLabel] = useState("");
  const [vcsToken, setVcsToken] = useState("");
  const [vcsBaseUrl, setVcsBaseUrl] = useState("");
  const [vcsUsername, setVcsUsername] = useState("");
  const vcsDialogRef = useRef<HTMLDialogElement | null>(null);
  const vcsTitleId = useId();
  useModalDialog(vcsDialogRef, vcsModalOpen);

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
      if (!resp.ok) throw new Error(data.detail || `Request failed (HTTP ${resp.status})`);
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

  const startOAuthConnect = async (provider: "github" | "gitlab") => {
    setError(null);
    setNotice(null);
    setOauthBusy(provider);
    try {
      const payload =
        provider === "gitlab"
          ? { label: vcsLabel.trim(), base_url: vcsBaseUrl.trim() || "https://gitlab.com" }
          : { label: vcsLabel.trim() };
      const data = await authFetch(`/api/cabinet/vcs/${provider}/start`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (!data?.authorize_url) {
        throw new Error(`Could not start ${provider} OAuth flow.`);
      }
      window.location.assign(String(data.authorize_url));
    } catch (err) {
      setError(err instanceof Error ? err.message : `Could not start ${provider} OAuth.`);
      setOauthBusy(null);
    }
  };

  useEffect(() => {
    if (user) void refreshAll();
    else {
      setSites([]);
      setVcsList([]);
      setExpandedRuns({});
    }
  }, [refreshAll, user]);

  useEffect(() => {
    if (!siteModalOpen || !siteVcsId) {
      setAvailableRepos([]);
      return;
    }
    authFetch(`/api/cabinet/vcs/${siteVcsId}/repos`)
      .then((list) => setAvailableRepos(Array.isArray(list) ? list : []))
      .catch(() => setAvailableRepos([]));
  }, [authFetch, siteModalOpen, siteVcsId]);

  const openNewSite = () => {
    setEditingSite(null);
    setSiteName("");
    setSiteUrl("https://");
    setSiteGoal("");
    setSiteDevice("desktop");
    setSitePersona("color_blind");
    setSiteVcsId("");
    setSiteRepo("");
    setSiteBranch("main");
    setSiteFilePath("");
    setSiteModalOpen(true);
  };

  const openEditSite = (site: SavedSiteDTO) => {
    setEditingSite(site);
    setSiteName(site.name);
    setSiteUrl(site.url);
    setSiteGoal(site.default_goal);
    setSiteDevice(site.default_device);
    setSitePersona(site.default_persona);
    setSiteVcsId(site.vcs_connection_id || "");
    setSiteRepo(site.repo_full_name || "");
    setSiteBranch(site.repo_branch || "main");
    setSiteFilePath(site.repo_file_path || "");
    setSiteModalOpen(true);
  };

  const saveSite = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const payload = {
        name: siteName.trim(),
        url: siteUrl.trim(),
        default_goal: siteGoal.trim(),
        default_device: siteDevice,
        default_persona: sitePersona,
        vcs_connection_id: siteVcsId || null,
        repo_full_name: siteRepo.trim(),
        repo_branch: siteBranch.trim() || "main",
        repo_file_path: siteFilePath.trim(),
      };
      if (editingSite) {
        await authFetch(`/api/cabinet/sites/${editingSite.id}`, {
          method: "PATCH",
          body: JSON.stringify(payload),
        });
        setNotice(`Updated "${payload.name}".`);
      } else {
        await authFetch("/api/cabinet/sites", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        setNotice(`Saved "${payload.name}" to your Private Cabinet.`);
      }
      siteDialogRef.current?.close();
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save website.");
    }
  };

  const deleteSite = async (site: SavedSiteDTO) => {
    try {
      await authFetch(`/api/cabinet/sites/${site.id}`, { method: "DELETE" });
      setNotice(`Removed "${site.name}".`);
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

  const connectVcs = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const created = (await authFetch("/api/cabinet/vcs", {
        method: "POST",
        body: JSON.stringify({
          provider: vcsProvider,
          label: vcsLabel.trim() || `${vcsProvider.toUpperCase()} Account`,
          token: vcsToken.trim(),
          base_url: vcsBaseUrl.trim(),
          username: vcsUsername.trim(),
        }),
      })) as VCSConnectionDTO;
      setVcsToken("");
      vcsDialogRef.current?.close();
      setNotice(`Connected ${created.provider.toUpperCase()} account @${created.account_handle} (token encrypted with Cloud KMS).`);
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not connect source code provider.");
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
    try {
      await authFetch(`/api/cabinet/vcs/${conn.id}`, { method: "DELETE" });
      setNotice(`Disconnected "${conn.label}".`);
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
                    <span className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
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
                  <span>Try Instant Guest Cabinet</span>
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
                {notice && (
                  <div className="alert-banner" style={{ marginBottom: 14, borderColor: "var(--accent-emerald)", background: "var(--accent-emerald-tint)" }}>
                    <CheckCircle2 size={15} aria-hidden="true" style={{ color: "var(--accent-emerald)" }} />
                    <span>{notice}</span>
                  </div>
                )}

                <div className="cabinet-section-bar">
                  <div>
                    <h2>Saved Websites ({sites.length})</h2>
                    <p>Launch any saved app straight into Studio with its encrypted auth decrypted in RAM only.</p>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button type="button" className="btn-secondary" aria-disabled={busy || undefined} onClick={() => !busy && void refreshAll()}>
                      <RefreshCw size={14} aria-hidden="true" />
                      <span>Refresh</span>
                    </button>
                    <button type="button" className="primary-cta" onClick={openNewSite}>
                      <Plus size={14} aria-hidden="true" />
                      <span>Add Website</span>
                    </button>
                  </div>
                </div>

                {sites.length === 0 ? (
                  <article className="promo-card" style={{ alignItems: "flex-start" }}>
                    <h3>No saved websites yet</h3>
                    <p>Add a staging URL, client portal, or public site to store its encrypted credentials and link a repository.</p>
                    <button type="button" className="primary-cta" onClick={openNewSite}>
                      <Plus size={14} aria-hidden="true" />
                      <span>Save Your First Website</span>
                    </button>
                  </article>
                ) : (
                  <div className="two-col-grid">
                    {sites.map((site) => (
                      <article key={site.id} className="promo-card">
                        <div className="card-top-row">
                          <span className="status-chip cobalt">
                            {site.default_device === "mobile" ? <Smartphone size={11} aria-hidden="true" /> : <Monitor size={11} aria-hidden="true" />}
                            {site.default_device === "mobile" ? "Mobile 390px" : "Desktop"}
                          </span>
                          {site.has_auth ? (
                            <span className="status-chip success">
                              <Lock size={11} aria-hidden="true" />
                              {site.auth_summary || "Encrypted Auth"}
                            </span>
                          ) : (
                            <span className="status-chip amber">No Auth</span>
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
                          <p className="mono" style={{ fontSize: 11.5, color: "var(--accent-emerald)" }}>
                            Last run: {site.last_status} · DOM {site.last_before_issues} → {site.last_after_issues ?? 0}
                          </p>
                        )}
                        <div className="cabinet-card-actions">
                          <a
                            href={`/studio?siteId=${site.id}`}
                            className="primary-cta"
                            style={{ textDecoration: "none" }}
                            onClick={(e) => {
                              e.preventDefault();
                              onNavigate("/studio", `?siteId=${site.id}`);
                            }}
                          >
                            <span>Open in Studio</span>
                            <ArrowRight size={14} aria-hidden="true" />
                          </a>
                          <button type="button" className="btn-secondary" onClick={() => setAuthSite(site)}>
                            <KeyRound size={13} aria-hidden="true" />
                            <span>Auth Vault</span>
                          </button>
                          <button type="button" className="btn-secondary" onClick={() => openEditSite(site)}>
                            <span>Edit</span>
                          </button>
                          <button type="button" className="btn-secondary" onClick={() => void toggleRuns(site.id)}>
                            <History size={13} aria-hidden="true" />
                            <span>Runs</span>
                          </button>
                          <button
                            type="button"
                            className="icon-btn"
                            aria-label={`Delete ${site.name}`}
                            onClick={() => void deleteSite(site)}
                          >
                            <Trash2 size={14} aria-hidden="true" />
                          </button>
                        </div>

                        {expandedRuns[site.id] && (
                          <div className="cabinet-runs-box">
                            {expandedRuns[site.id].length === 0 ? (
                              <span style={{ fontSize: 12, color: "var(--text-muted)" }}>No recorded runs yet.</span>
                            ) : (
                              expandedRuns[site.id].map((r) => (
                                <div key={r.id} className="cabinet-run-row">
                                  <span className="mono">{r.persona} · {r.device}</span>
                                  <span>{r.before_status} → <strong>{r.after_status}</strong></span>
                                  <span className="mono">DOM {r.before_issues_count} → {r.after_issues_count}</span>
                                </div>
                              ))
                            )}
                          </div>
                        )}
                      </article>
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
                    <h2>Connected Source Code Systems ({vcsList.length})</h2>
                    <p>Connect GitHub, GitLab (SaaS or self-hosted), or Bitbucket Cloud to open PRs/MRs without pasting tokens again.</p>
                  </div>
                  <button
                    type="button"
                    className="btn-emerald"
                    onClick={() => {
                      setVcsProvider("github");
                      setVcsLabel("");
                      setVcsToken("");
                      setVcsBaseUrl("");
                      setVcsUsername("");
                      setVcsModalOpen(true);
                    }}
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
                    {vcsList.map((conn) => {
                      const modeLabel =
                        conn.auth_mode === "github_app"
                          ? conn.repo_selection === "selected"
                            ? "GitHub App · Selected Repos"
                            : "GitHub App"
                          : conn.auth_mode === "oauth"
                            ? "OAuth (KMS Encrypted)"
                            : "KMS Encrypted";
                      return (
                        <article key={conn.id} className="promo-card">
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
                            <button type="button" className="btn-secondary" onClick={() => void testVcs(conn)}>
                              <span>Test Connection</span>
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
                              onClick={() => void deleteVcs(conn)}
                            >
                              <Trash2 size={14} aria-hidden="true" />
                            </button>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                )}
              </div>
            </section>
          </>
        )}
      </main>

      {/* Add / Edit Saved Site Dialog */}
      <dialog
        ref={siteDialogRef}
        className="pr-dialog auth-dialog"
        aria-labelledby={siteTitleId}
        {...({ closedby: "any" } as Record<string, string>)}
        onClose={(e) => {
          e.currentTarget.returnValue = "";
          setSiteModalOpen(false);
        }}
      >
        <div className="dialog-head">
          <h2 id={siteTitleId}>{editingSite ? "Edit Saved Website" : "Add Website to Cabinet"}</h2>
          <button type="button" className="icon-btn" aria-label="Close site dialog" onClick={() => siteDialogRef.current?.close()}>
            <X size={16} aria-hidden="true" />
          </button>
        </div>
        <form className="dialog-body" onSubmit={(e) => void saveSite(e)}>
          <div className="dialog-form-grid">
            <div className="form-field">
              <label htmlFor="cab-site-name">Site Name</label>
              <input id="cab-site-name" className="studio-input" required value={siteName} onChange={(e) => setSiteName(e.target.value)} placeholder="Staging Checkout" />
            </div>
            <div className="form-field">
              <label htmlFor="cab-site-url">Website URL</label>
              <input id="cab-site-url" className="studio-input" required value={siteUrl} onChange={(e) => setSiteUrl(e.target.value)} placeholder="https://staging.example.com" />
            </div>
          </div>
          <div className="form-field">
            <label htmlFor="cab-site-goal">Default Audit Goal</label>
            <input id="cab-site-goal" className="studio-input" value={siteGoal} onChange={(e) => setSiteGoal(e.target.value)} placeholder="Sign in with {{LOGIN_PASS}} and complete checkout." />
          </div>
          <div className="dialog-form-grid">
            <div className="form-field">
              <label htmlFor="cab-site-device">Default Device</label>
              <select id="cab-site-device" className="studio-input" value={siteDevice} onChange={(e) => setSiteDevice(e.target.value as DeviceProfile)}>
                <option value="desktop">Desktop (1280×800)</option>
                <option value="mobile">Mobile (390×844 Touch)</option>
              </select>
            </div>
            <div className="form-field">
              <label htmlFor="cab-site-persona">Default Disability Lens</label>
              <select id="cab-site-persona" className="studio-input" value={sitePersona} onChange={(e) => setSitePersona(e.target.value as PersonaId)}>
                {PERSONA_OPTIONS.map((p) => (
                  <option key={p.id} value={p.id}>{p.label}</option>
                ))}
              </select>
            </div>
          </div>

          {vcsList.length > 0 && (
            <>
              <div className="form-field">
                <label htmlFor="cab-site-vcs">Link Source Code Provider (optional)</label>
                <select id="cab-site-vcs" className="studio-input" value={siteVcsId} onChange={(e) => setSiteVcsId(e.target.value)}>
                  <option value="">None</option>
                  {vcsList.map((c) => (
                    <option key={c.id} value={c.id}>{c.label} ({c.provider})</option>
                  ))}
                </select>
              </div>
              {siteVcsId && (
                <div className="dialog-form-grid">
                  <div className="form-field">
                    <label htmlFor="cab-site-repo">Repository</label>
                    <input
                      id="cab-site-repo"
                      list="cab-repo-datalist"
                      className="studio-input"
                      value={siteRepo}
                      onChange={(e) => setSiteRepo(e.target.value)}
                      placeholder="owner/repo"
                    />
                    <datalist id="cab-repo-datalist">
                      {availableRepos.map((r) => (
                        <option key={r.full_name} value={r.full_name} />
                      ))}
                    </datalist>
                  </div>
                  <div className="form-field">
                    <label htmlFor="cab-site-branch">Default Branch</label>
                    <input id="cab-site-branch" className="studio-input" value={siteBranch} onChange={(e) => setSiteBranch(e.target.value)} placeholder="main" />
                  </div>
                </div>
              )}
              {siteVcsId && (
                <div className="form-field">
                  <label htmlFor="cab-site-file">Default Source File Path (optional)</label>
                  <input id="cab-site-file" className="studio-input" value={siteFilePath} onChange={(e) => setSiteFilePath(e.target.value)} placeholder="src/App.tsx or index.html" />
                </div>
              )}
            </>
          )}

          <div className="wcag-dialog-footer">
            <button type="button" className="btn-secondary" onClick={() => siteDialogRef.current?.close()}>Cancel</button>
            <button type="submit" className="primary-cta">{editingSite ? "Save Changes" : "Add Website"}</button>
          </div>
        </form>
      </dialog>

      {/* Connect Source Code Provider Dialog */}
      <dialog
        ref={vcsDialogRef}
        className="pr-dialog auth-dialog"
        aria-labelledby={vcsTitleId}
        {...({ closedby: "any" } as Record<string, string>)}
        onClose={(e) => {
          e.currentTarget.returnValue = "";
          setVcsModalOpen(false);
        }}
      >
        <div className="dialog-head">
          <h2 id={vcsTitleId}>Connect Source Code System</h2>
          <button type="button" className="icon-btn" aria-label="Close provider dialog" onClick={() => vcsDialogRef.current?.close()}>
            <X size={16} aria-hidden="true" />
          </button>
        </div>
        <form className="dialog-body" onSubmit={(e) => void connectVcs(e)}>
          <div className="vcs-oauth-box">
            <div className="vcs-oauth-head">
              <strong>1-Click OAuth (Recommended)</strong>
              <span className="status-chip success">Per-Repo Selection</span>
            </div>
            <p className="card-body">
              Install our GitHub App to pick <strong>only specific repositories</strong> with short-lived 1-hour tokens — no personal access token needed.
            </p>
            <div className="vcs-oauth-actions">
              <button
                type="button"
                className="btn-emerald"
                disabled={!oauthProviders?.github_app.enabled || oauthBusy !== null}
                onClick={() => void startOAuthConnect("github")}
              >
                <GitBranch size={14} aria-hidden="true" />
                <span>{oauthBusy === "github" ? "Redirecting to GitHub…" : "Connect GitHub (Select Repos)"}</span>
              </button>
              <button
                type="button"
                className="btn-secondary"
                disabled={!oauthProviders?.gitlab_oauth.enabled || oauthBusy !== null}
                onClick={() => void startOAuthConnect("gitlab")}
              >
                <ExternalLink size={14} aria-hidden="true" />
                <span>{oauthBusy === "gitlab" ? "Redirecting to GitLab…" : "Connect GitLab (OAuth)"}</span>
              </button>
            </div>
            {(!oauthProviders?.github_app.enabled || !oauthProviders?.gitlab_oauth.enabled) && (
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
            <span>Or connect with Access Token / Self-Hosted</span>
          </div>

          <div className="auth-sec-banner">
            <ShieldCheck size={16} aria-hidden="true" style={{ color: "var(--accent-emerald)", flexShrink: 0 }} />
            <span>Your token is verified once, encrypted with <strong>Cloud KMS AES-256-GCM</strong> (AAD-bound to your UID), and never returned to the browser.</span>
          </div>
          <div className="dialog-form-grid">
            <div className="form-field">
              <label htmlFor="vcs-provider">Provider</label>
              <select id="vcs-provider" className="studio-input" value={vcsProvider} onChange={(e) => setVcsProvider(e.target.value as VCSProviderType)}>
                <option value="github">GitHub</option>
                <option value="gitlab">GitLab (SaaS / Self-Hosted)</option>
                <option value="bitbucket">Bitbucket Cloud</option>
              </select>
            </div>
            <div className="form-field">
              <label htmlFor="vcs-label">Connection Label</label>
              <input id="vcs-label" className="studio-input" required value={vcsLabel} onChange={(e) => setVcsLabel(e.target.value)} placeholder="Work GitHub" />
            </div>
          </div>
          {vcsProvider === "gitlab" && (
            <div className="form-field">
              <label htmlFor="vcs-base-url">GitLab Base URL (optional, defaults to https://gitlab.com)</label>
              <input id="vcs-base-url" className="studio-input" value={vcsBaseUrl} onChange={(e) => setVcsBaseUrl(e.target.value)} placeholder="https://gitlab.company.com" />
            </div>
          )}
          {vcsProvider === "bitbucket" && (
            <div className="form-field">
              <label htmlFor="vcs-username">Bitbucket Username (for App Password)</label>
              <input id="vcs-username" className="studio-input" value={vcsUsername} onChange={(e) => setVcsUsername(e.target.value)} placeholder="your-bitbucket-username" />
            </div>
          )}
          <div className="form-field">
            <label htmlFor="vcs-token">Access Token / App Password</label>
            <input id="vcs-token" type="password" className="studio-input" required autoComplete="off" value={vcsToken} onChange={(e) => setVcsToken(e.target.value)} placeholder="Token with repo write + PR/MR scopes" />
          </div>
          <div className="wcag-dialog-footer">
            <button type="button" className="btn-secondary" onClick={() => vcsDialogRef.current?.close()}>Cancel</button>
            <button type="submit" className="btn-emerald">Verify &amp; Save Encrypted</button>
          </div>
        </form>
      </dialog>

      {/* Write-Only Encrypted Auth Vault Dialog for a Saved Site */}
      <AuthSecretsDialog
        open={Boolean(authSite)}
        onClose={() => setAuthSite(null)}
        value={EMPTY_AUTH}
        onSave={(cfg) => void saveEncryptedSiteAuth(cfg)}
        onInsertPlaceholder={(tok) => {
          setSiteGoal((g) => `${g.trim()} ${tok}`.trim());
        }}
      />

      <SiteFooter onNavigate={onNavigate} />
    </div>
  );
}
