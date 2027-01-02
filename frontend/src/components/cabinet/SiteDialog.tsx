import { useEffect, useId, useRef, useState } from "react";
import { X } from "lucide-react";
import type { DeviceProfile, PersonaId, SavedSiteDTO, VCSConnectionDTO, VCSRepoItem } from "../../types";
import { useModalDialog } from "./useModalDialog";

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

interface SiteDialogProps {
  /** The website to edit, or null for a new website. */
  site: SavedSiteDTO | null;
  vcsList: VCSConnectionDTO[];
  authFetch: (path: string, init?: RequestInit) => Promise<any>;
  onClose: () => void;
  onSaved: (message: string) => void;
}

/** Form for a saved website. Render it only while it is open: each opening starts with fresh values. */
export function SiteDialog({ site, vcsList, authFetch, onClose, onSaved }: SiteDialogProps) {
  const [name, setName] = useState(site?.name ?? "");
  const [url, setUrl] = useState(site?.url ?? "https://");
  const [goal, setGoal] = useState(site?.default_goal ?? "");
  const [device, setDevice] = useState<DeviceProfile>(site?.default_device ?? "desktop");
  const [persona, setPersona] = useState<PersonaId>(site?.default_persona ?? "color_blind");
  const [vcsId, setVcsId] = useState(site?.vcs_connection_id || "");
  const [repo, setRepo] = useState(site?.repo_full_name || "");
  const [branch, setBranch] = useState(site?.repo_branch || "main");
  const [filePath, setFilePath] = useState(site?.repo_file_path || "");
  const [availableRepos, setAvailableRepos] = useState<VCSRepoItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  useModalDialog(dialogRef, true);

  useEffect(() => {
    setAvailableRepos([]);
    if (!vcsId) return;
    let stale = false;
    authFetch(`/api/cabinet/vcs/${vcsId}/repos`)
      .then((list) => !stale && setAvailableRepos(Array.isArray(list) ? list : []))
      .catch(() => {});
    return () => {
      stale = true;
    };
  }, [authFetch, vcsId]);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (saving) return;
    setError(null);
    setSaving(true);
    const payload = {
      name: name.trim(),
      url: url.trim(),
      default_goal: goal.trim(),
      default_device: device,
      default_persona: persona,
      vcs_connection_id: vcsId || null,
      repo_full_name: repo.trim(),
      repo_branch: branch.trim() || "main",
      repo_file_path: filePath.trim(),
    };
    try {
      await authFetch(site ? `/api/cabinet/sites/${site.id}` : "/api/cabinet/sites", {
        method: site ? "PATCH" : "POST",
        body: JSON.stringify(payload),
      });
      dialogRef.current?.close();
      onSaved(site ? `Updated "${payload.name}".` : `Saved "${payload.name}" to your Private Cabinet.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save website.");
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
        <h2 id={titleId}>{site ? "Edit Saved Website" : "Add Website to Cabinet"}</h2>
        <button type="button" className="icon-btn" aria-label="Close site dialog" onClick={() => dialogRef.current?.close()}>
          <X size={16} aria-hidden="true" />
        </button>
      </div>
      <form className="dialog-body" onSubmit={(e) => void save(e)}>
        <div className="dialog-form-grid">
          <div className="form-field">
            <label htmlFor="cab-site-name">Site Name</label>
            <input id="cab-site-name" className="studio-input" required value={name} onChange={(e) => setName(e.target.value)} placeholder="Staging Checkout" />
          </div>
          <div className="form-field">
            <label htmlFor="cab-site-url">Website URL</label>
            <input id="cab-site-url" className="studio-input" required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://staging.example.com" />
          </div>
        </div>
        <div className="form-field">
          <label htmlFor="cab-site-goal">Default Audit Goal</label>
          <input id="cab-site-goal" className="studio-input" value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="Sign in with {{LOGIN_PASS}} and complete checkout." />
        </div>
        <div className="dialog-form-grid">
          <div className="form-field">
            <label htmlFor="cab-site-device">Default Device</label>
            <select id="cab-site-device" className="studio-input" value={device} onChange={(e) => setDevice(e.target.value as DeviceProfile)}>
              <option value="desktop">Desktop (1280×800)</option>
              <option value="mobile">Mobile (390×844 Touch)</option>
            </select>
          </div>
          <div className="form-field">
            <label htmlFor="cab-site-persona">Default Disability Lens</label>
            <select id="cab-site-persona" className="studio-input" value={persona} onChange={(e) => setPersona(e.target.value as PersonaId)}>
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
              <select id="cab-site-vcs" className="studio-input" value={vcsId} onChange={(e) => setVcsId(e.target.value)}>
                <option value="">None</option>
                {vcsList.map((c) => (
                  <option key={c.id} value={c.id}>{c.label} ({c.provider})</option>
                ))}
              </select>
            </div>
            {vcsId && (
              <div className="dialog-form-grid">
                <div className="form-field">
                  <label htmlFor="cab-site-repo">Repository</label>
                  <input
                    id="cab-site-repo"
                    list="cab-repo-datalist"
                    className="studio-input"
                    value={repo}
                    onChange={(e) => setRepo(e.target.value)}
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
                  <input id="cab-site-branch" className="studio-input" value={branch} onChange={(e) => setBranch(e.target.value)} placeholder="main" />
                </div>
              </div>
            )}
            {vcsId && (
              <div className="form-field">
                <label htmlFor="cab-site-file">Default Source File Path (optional)</label>
                <input id="cab-site-file" className="studio-input" value={filePath} onChange={(e) => setFilePath(e.target.value)} placeholder="src/App.tsx or index.html" />
              </div>
            )}
          </>
        )}

        {error && (
          <div className="alert-banner" role="alert">
            <span>{error}</span>
          </div>
        )}
        <div className="wcag-dialog-footer">
          <button type="button" className="btn-secondary" onClick={() => dialogRef.current?.close()}>Cancel</button>
          <button type="submit" className="primary-cta" aria-disabled={saving || undefined}>{site ? "Save Changes" : "Add Website"}</button>
        </div>
      </form>
    </dialog>
  );
}
