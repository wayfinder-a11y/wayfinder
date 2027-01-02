import { useEffect, useId, useRef, useState } from "react";
import { KeyRound, Lock, Plus, ShieldCheck, Trash2, X } from "lucide-react";
import type { AuthConfig } from "../types";
import { onRovingKeyDown } from "../utils/rovingKeys";

interface AuthSecretsDialogProps {
  open: boolean;
  onClose: () => void;
  value: AuthConfig;
  onSave: (config: AuthConfig | null) => void;
  onInsertPlaceholder?: (token: string) => void;
  /** The saved values are never sent to the browser, so an empty form must not delete them. */
  writeOnly?: boolean;
}

type AuthTab = "headers" | "cookies" | "storage" | "secrets";

interface KVRow {
  id: string;
  key: string;
  value: string;
}

let rowSeq = 1;
const toRows = (rec: Record<string, string>): KVRow[] =>
  Object.entries(rec || {}).map(([key, value]) => ({ id: `r-${rowSeq++}`, key, value }));

const fromRows = (rows: KVRow[]): Record<string, string> => {
  const out: Record<string, string> = {};
  for (const r of rows) {
    const k = r.key.trim();
    if (k && r.value) out[k] = r.value;
  }
  return out;
};

export function hasAnyAuth(cfg: AuthConfig | null): boolean {
  if (!cfg) return false;
  return Boolean(
    Object.keys(cfg.headers).length ||
      cfg.basic_username.trim() ||
      cfg.basic_password ||
      cfg.cookie_header.trim() ||
      Object.keys(cfg.local_storage).length ||
      Object.keys(cfg.session_storage).length ||
      Object.keys(cfg.secrets).length,
  );
}

export function AuthSecretsDialog({
  open,
  onClose,
  value,
  onSave,
  onInsertPlaceholder,
  writeOnly = false,
}: AuthSecretsDialogProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  const basicUserId = useId();
  const basicPassId = useId();
  const cookieId = useId();

  const [tab, setTab] = useState<AuthTab>("headers");
  const [headerRows, setHeaderRows] = useState<KVRow[]>([]);
  const [basicUser, setBasicUser] = useState("");
  const [basicPass, setBasicPass] = useState("");
  const [cookieHeader, setCookieHeader] = useState("");
  const [lsRows, setLsRows] = useState<KVRow[]>([]);
  const [ssRows, setSsRows] = useState<KVRow[]>([]);
  const [secretRows, setSecretRows] = useState<KVRow[]>([]);

  useEffect(() => {
    if (!open) return;
    setHeaderRows(toRows(value.headers).length ? toRows(value.headers) : [{ id: `r-${rowSeq++}`, key: "Authorization", value: "" }]);
    setBasicUser(value.basic_username || "");
    setBasicPass(value.basic_password || "");
    setCookieHeader(value.cookie_header || "");
    setLsRows(toRows(value.local_storage));
    setSsRows(toRows(value.session_storage));
    setSecretRows(
      toRows(value.secrets).length
        ? toRows(value.secrets)
        : [
            { id: `r-${rowSeq++}`, key: "LOGIN_EMAIL", value: "" },
            { id: `r-${rowSeq++}`, key: "LOGIN_PASS", value: "" },
          ],
    );
  }, [open, value]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) dlg.showModal();
    else if (!open && dlg.open) dlg.close();
  }, [open]);

  useEffect(() => {
    const dlg = dialogRef.current;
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
  }, []);

  const updateRow = (
    setter: React.Dispatch<React.SetStateAction<KVRow[]>>,
    id: string,
    field: "key" | "value",
    next: string,
  ) => {
    setter((prev) => prev.map((r) => (r.id === id ? { ...r, [field]: next } : r)));
  };

  const removeRow = (setter: React.Dispatch<React.SetStateAction<KVRow[]>>, id: string) => {
    setter((prev) => prev.filter((r) => r.id !== id));
  };

  const handleSave = () => {
    const secretsRec: Record<string, string> = {};
    for (const r of secretRows) {
      const norm = r.key.trim().toUpperCase().replace(/[^A-Z0-9_]/g, "_");
      if (norm && r.value) secretsRec[norm] = r.value;
    }
    const nextCfg: AuthConfig = {
      headers: fromRows(headerRows),
      basic_username: basicUser.trim(),
      basic_password: basicPass,
      cookie_header: cookieHeader.trim(),
      local_storage: fromRows(lsRows),
      session_storage: fromRows(ssRows),
      secrets: secretsRec,
    };
    if (hasAnyAuth(nextCfg)) onSave(nextCfg);
    else if (!writeOnly) onSave(null);
    dialogRef.current?.close();
  };

  const handleClear = () => {
    onSave(null);
    dialogRef.current?.close();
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
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Lock size={16} aria-hidden="true" style={{ color: "var(--accent-emerald)" }} />
          <h2 id={titleId}>Session Auth &amp; Secret Vault</h2>
        </div>
        <button
          type="button"
          className="icon-btn"
          aria-label="Close auth settings"
          onClick={() => dialogRef.current?.close()}
        >
          <X size={16} aria-hidden="true" />
        </button>
      </div>

      <div className="dialog-body">
        <div className="auth-sec-banner">
          <ShieldCheck size={16} aria-hidden="true" style={{ color: "var(--accent-emerald)", flexShrink: 0 }} />
          <span>
            {writeOnly ? (
              <>
                <strong>Encrypted with Cloud KMS · Origin-scoped · Never sent to Gemini.</strong> Saved values are never
                shown here. New values replace <strong>all</strong> saved values. To delete them, select Clear All.
              </>
            ) : (
              <>
                <strong>In-memory only · Origin-scoped · Never sent to Gemini.</strong> Headers, cookies, and storage
                apply strictly to the exact target origin and wipe automatically when your session closes.
              </>
            )}
          </span>
        </div>

        <div className="segmented-toggle auth-tabs" role="tablist" aria-label="Authentication method" onKeyDown={onRovingKeyDown}>
          {(
            [
              ["headers", "Headers / Basic"],
              ["cookies", "Cookies"],
              ["storage", "Storage"],
              ["secrets", "{{SECRETS}}"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              id={`auth-tab-${id}`}
              aria-selected={tab === id}
              aria-controls={tab === id ? "auth-tabpanel" : undefined}
              tabIndex={tab === id ? 0 : -1}
              className={tab === id ? "active-tab" : ""}
              onClick={() => setTab(id)}
            >
              {label}
            </button>
          ))}
        </div>

        {tab === "headers" && (
          <div role="tabpanel" id="auth-tabpanel" aria-labelledby={`auth-tab-${tab}`} className="auth-panel">
            <p className="card-body">
              Injected via origin-checked routing — never leaked to CDNs, analytics, or third-party scripts.
            </p>
            <div className="auth-kv-list">
              {headerRows.map((row, idx) => (
                <div key={row.id} className="auth-kv-row">
                  <label className="visually-hidden" htmlFor={`${row.id}-k`}>Header name {idx + 1}</label>
                  <input
                    id={`${row.id}-k`}
                    className="studio-input"
                    placeholder="Header (e.g. Authorization)"
                    value={row.key}
                    onChange={(e) => updateRow(setHeaderRows, row.id, "key", e.target.value)}
                  />
                  <label className="visually-hidden" htmlFor={`${row.id}-v`}>Header value {idx + 1}</label>
                  <input
                    id={`${row.id}-v`}
                    type="password"
                    className="studio-input"
                    placeholder="Bearer token or API key"
                    value={row.value}
                    autoComplete="off"
                    onChange={(e) => updateRow(setHeaderRows, row.id, "value", e.target.value)}
                  />
                  <button
                    type="button"
                    className="icon-btn"
                    aria-label={`Remove header row ${idx + 1}`}
                    onClick={() => removeRow(setHeaderRows, row.id)}
                  >
                    <Trash2 size={14} aria-hidden="true" />
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="btn-secondary"
                style={{ alignSelf: "flex-start" }}
                onClick={() => setHeaderRows((p) => [...p, { id: `r-${rowSeq++}`, key: "", value: "" }])}
              >
                <Plus size={14} aria-hidden="true" />
                <span>Add Header</span>
              </button>
            </div>

            <div className="dialog-form-grid" style={{ marginTop: 8 }}>
              <div className="form-field">
                <label htmlFor={basicUserId}>HTTP Basic Auth Username (optional)</label>
                <input
                  id={basicUserId}
                  className="studio-input"
                  value={basicUser}
                  autoComplete="off"
                  placeholder="staging-user"
                  onChange={(e) => setBasicUser(e.target.value)}
                />
              </div>
              <div className="form-field">
                <label htmlFor={basicPassId}>HTTP Basic Auth Password</label>
                <input
                  id={basicPassId}
                  type="password"
                  className="studio-input"
                  value={basicPass}
                  autoComplete="off"
                  placeholder="••••••••"
                  onChange={(e) => setBasicPass(e.target.value)}
                />
              </div>
            </div>
          </div>
        )}

        {tab === "cookies" && (
          <div role="tabpanel" id="auth-tabpanel" aria-labelledby={`auth-tab-${tab}`} className="auth-panel">
            <div className="form-field">
              <label htmlFor={cookieId}>Cookie Header String (scoped to target origin)</label>
              <textarea
                id={cookieId}
                className="studio-input"
                rows={4}
                placeholder="session_id=abc123; csrf=xyz789"
                value={cookieHeader}
                autoComplete="off"
                onChange={(e) => setCookieHeader(e.target.value)}
                style={{ fontFamily: "var(--font-mono)", fontSize: 12, padding: 10 }}
              />
            </div>
          </div>
        )}

        {tab === "storage" && (
          <div role="tabpanel" id="auth-tabpanel" aria-labelledby={`auth-tab-${tab}`} className="auth-panel">
            <span className="mobile-sheet-label">localStorage (origin-guarded init script)</span>
            <div className="auth-kv-list">
              {lsRows.map((row, idx) => (
                <div key={row.id} className="auth-kv-row">
                  <label className="visually-hidden" htmlFor={`${row.id}-k`}>localStorage key {idx + 1}</label>
                  <input
                    id={`${row.id}-k`}
                    className="studio-input"
                    placeholder="auth_token"
                    value={row.key}
                    onChange={(e) => updateRow(setLsRows, row.id, "key", e.target.value)}
                  />
                  <label className="visually-hidden" htmlFor={`${row.id}-v`}>localStorage value {idx + 1}</label>
                  <input
                    id={`${row.id}-v`}
                    type="password"
                    className="studio-input"
                    placeholder="JWT or value"
                    value={row.value}
                    autoComplete="off"
                    onChange={(e) => updateRow(setLsRows, row.id, "value", e.target.value)}
                  />
                  <button
                    type="button"
                    className="icon-btn"
                    aria-label={`Remove localStorage row ${idx + 1}`}
                    onClick={() => removeRow(setLsRows, row.id)}
                  >
                    <Trash2 size={14} aria-hidden="true" />
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="btn-secondary"
                style={{ alignSelf: "flex-start" }}
                onClick={() => setLsRows((p) => [...p, { id: `r-${rowSeq++}`, key: "", value: "" }])}
              >
                <Plus size={14} aria-hidden="true" />
                <span>Add localStorage Key</span>
              </button>
            </div>

            <span className="mobile-sheet-label" style={{ marginTop: 8 }}>sessionStorage</span>
            <div className="auth-kv-list">
              {ssRows.map((row, idx) => (
                <div key={row.id} className="auth-kv-row">
                  <label className="visually-hidden" htmlFor={`${row.id}-k`}>sessionStorage key {idx + 1}</label>
                  <input
                    id={`${row.id}-k`}
                    className="studio-input"
                    placeholder="session_key"
                    value={row.key}
                    onChange={(e) => updateRow(setSsRows, row.id, "key", e.target.value)}
                  />
                  <label className="visually-hidden" htmlFor={`${row.id}-v`}>sessionStorage value {idx + 1}</label>
                  <input
                    id={`${row.id}-v`}
                    type="password"
                    className="studio-input"
                    placeholder="Value"
                    value={row.value}
                    autoComplete="off"
                    onChange={(e) => updateRow(setSsRows, row.id, "value", e.target.value)}
                  />
                  <button
                    type="button"
                    className="icon-btn"
                    aria-label={`Remove sessionStorage row ${idx + 1}`}
                    onClick={() => removeRow(setSsRows, row.id)}
                  >
                    <Trash2 size={14} aria-hidden="true" />
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="btn-secondary"
                style={{ alignSelf: "flex-start" }}
                onClick={() => setSsRows((p) => [...p, { id: `r-${rowSeq++}`, key: "", value: "" }])}
              >
                <Plus size={14} aria-hidden="true" />
                <span>Add sessionStorage Key</span>
              </button>
            </div>
          </div>
        )}

        {tab === "secrets" && (
          <div role="tabpanel" id="auth-tabpanel" aria-labelledby={`auth-tab-${tab}`} className="auth-panel">
            <p className="card-body">
              Gemini only sees the placeholder name (e.g., <code>{`{{LOGIN_PASS}}`}</code>). Playwright injects the
              real value privately inside <code>keyboard.type()</code> and redacts it from all logs, probes, and reports.
            </p>
            <div className="auth-kv-list">
              {secretRows.map((row, idx) => {
                const token = row.key.trim().toUpperCase().replace(/[^A-Z0-9_]/g, "_");
                return (
                  <div key={row.id} className="auth-kv-row auth-secret-row">
                    <label className="visually-hidden" htmlFor={`${row.id}-k`}>Secret name {idx + 1}</label>
                    <input
                      id={`${row.id}-k`}
                      className="studio-input mono"
                      placeholder="LOGIN_PASS"
                      value={row.key}
                      onChange={(e) => updateRow(setSecretRows, row.id, "key", e.target.value)}
                    />
                    <label className="visually-hidden" htmlFor={`${row.id}-v`}>Secret value {idx + 1}</label>
                    <input
                      id={`${row.id}-v`}
                      type="password"
                      className="studio-input"
                      placeholder="Secret value (masked)"
                      value={row.value}
                      autoComplete="off"
                      onChange={(e) => updateRow(setSecretRows, row.id, "value", e.target.value)}
                    />
                    {onInsertPlaceholder && (
                      <button
                        type="button"
                        className="btn-secondary"
                        disabled={!token}
                        onClick={() => onInsertPlaceholder(`{{${token}}}`)}
                        title={`Insert {{${token}}} into Goal`}
                      >
                        <KeyRound size={13} aria-hidden="true" />
                        <span>Use</span>
                      </button>
                    )}
                    <button
                      type="button"
                      className="icon-btn"
                      aria-label={`Remove secret row ${idx + 1}`}
                      onClick={() => removeRow(setSecretRows, row.id)}
                    >
                      <Trash2 size={14} aria-hidden="true" />
                    </button>
                  </div>
                );
              })}
              <button
                type="button"
                className="btn-secondary"
                style={{ alignSelf: "flex-start" }}
                onClick={() => setSecretRows((p) => [...p, { id: `r-${rowSeq++}`, key: "", value: "" }])}
              >
                <Plus size={14} aria-hidden="true" />
                <span>Add Secret</span>
              </button>
            </div>
          </div>
        )}

        <div className="wcag-dialog-footer" style={{ flexWrap: "wrap", gap: 8 }}>
          <button type="button" className="btn-secondary" onClick={handleClear}>
            Clear All
          </button>
          <div className="wcag-dialog-actions" style={{ flexWrap: "wrap", gap: 8 }}>
            <button type="button" className="btn-secondary" onClick={() => dialogRef.current?.close()}>
              Cancel
            </button>
            <button type="button" className="primary-cta" onClick={handleSave}>
              Save &amp; Reload Preview
            </button>
          </div>
        </div>
      </div>
    </dialog>
  );
}
