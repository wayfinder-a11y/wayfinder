import { useEffect, useId, useState, useRef } from "react";
import { flushSync } from "react-dom";
import { Check, Code2, Copy, Download, ExternalLink, FileCode2, GitBranch, GitPullRequest, Loader2, Terminal, X } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import type { CreatePRResponse, PatchProposal, RunSummary, SourceDiffResponse, VCSConnectionDTO, VCSRepoItem } from "../types";
import { formatReadableCss, formatReadableDiff } from "../utils/exportReport";
import { apiErrorText } from "../utils/apiError";

interface PullRequestDialogProps {
  open: boolean;
  onClose: () => void;
  demoId: string | null;
  patch: PatchProposal | null;
  summary: RunSummary | null;
  linkedVcsId?: string | null;
  linkedRepo?: string;
  linkedBranch?: string;
  linkedFilePath?: string;
  onPRCreated: (prUrl: string) => void;
}

type DiffMode = "demo" | "connected" | "github" | "paste";

export function PullRequestDialog({
  open,
  onClose,
  demoId,
  patch,
  summary,
  linkedVcsId = null,
  linkedRepo = "",
  linkedBranch = "main",
  linkedFilePath = "",
  onPRCreated,
}: PullRequestDialogProps) {
  const { user, getIdToken } = useAuth();
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const repoId = useId();
  const pathId = useId();
  const pasteFileId = useId();
  const pasteCodeId = useId();
  const tokenId = useId();
  const branchId = useId();
  const connId = useId();

  const [mode, setMode] = useState<DiffMode>(linkedVcsId ? "connected" : demoId ? "demo" : "paste");
  const [repo, setRepo] = useState(linkedRepo || "");
  const [filePath, setFilePath] = useState(linkedFilePath || "");
  const [pasteFileName, setPasteFileName] = useState("src/Checkout.tsx");
  const [pastedCode, setPastedCode] = useState("");
  const [baseBranch, setBaseBranch] = useState(linkedBranch || "main");
  const [githubToken, setGithubToken] = useState("");
  const [vcsList, setVcsList] = useState<VCSConnectionDTO[]>([]);
  const [selectedVcsId, setSelectedVcsId] = useState(linkedVcsId || "");
  const [vcsRepos, setVcsRepos] = useState<VCSRepoItem[]>([]);

  useEffect(() => {
    if (open && linkedVcsId) {
      setMode("connected");
      setSelectedVcsId(linkedVcsId);
      if (linkedRepo) setRepo(linkedRepo);
      if (linkedBranch) setBaseBranch(linkedBranch);
      if (linkedFilePath) setFilePath(linkedFilePath);
    }
  }, [open, linkedVcsId, linkedRepo, linkedBranch, linkedFilePath]);

  useEffect(() => {
    if (!open || !user) return;
    getIdToken().then((tok) => {
      if (!tok) return;
      fetch("/api/cabinet/vcs", { headers: { Authorization: `Bearer ${tok}` } })
        .then((r) => (r.ok ? r.json() : []))
        .then((list) => {
          if (Array.isArray(list)) {
            setVcsList(list);
            if (!selectedVcsId && list.length) setSelectedVcsId(list[0].id);
          }
        })
        .catch(() => {});
    });
  }, [open, user, getIdToken, selectedVcsId]);

  useEffect(() => {
    if (!open || !user || mode !== "connected" || !selectedVcsId) return;
    getIdToken().then((tok) => {
      if (!tok) return;
      fetch(`/api/cabinet/vcs/${selectedVcsId}/repos`, { headers: { Authorization: `Bearer ${tok}` } })
        .then((r) => (r.ok ? r.json() : []))
        .then((list) => setVcsRepos(Array.isArray(list) ? list : []))
        .catch(() => setVcsRepos([]));
    });
  }, [open, user, mode, selectedVcsId, getIdToken]);

  const [loadingDiff, setLoadingDiff] = useState(false);
  const [diffResult, setDiffResult] = useState<SourceDiffResponse | null>(null);
  const [creatingPR, setCreatingPR] = useState(false);
  const [prResult, setPrResult] = useState<CreatePRResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

  // The button goes away with the demo result, so the focus moves to the first field of the next step
  const goToOwnRepository = () => {
    flushSync(() => {
      setMode("github");
      setError(null);
    });
    document.getElementById(repoId)?.focus();
  };

  // A source change belongs to one patch and one target. When one of them changes, the old
  // change must go away, because "Open PR" would send it to the wrong place.
  const changeKey = JSON.stringify([
    patch?.css_patch,
    patch?.js_patch,
    mode,
    ...(mode === "demo" ? [demoId] : []),
    ...(mode === "paste" ? [pasteFileName, pastedCode] : []),
    ...(mode === "github" ? [repo, filePath] : []),
    ...(mode === "connected" ? [selectedVcsId, repo, filePath, baseBranch] : []),
  ]);
  const changeKeyRef = useRef(changeKey);
  useEffect(() => {
    changeKeyRef.current = changeKey;
    setDiffResult(null);
    setPrResult(null);
  }, [changeKey]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      dlg.showModal();
    } else if (!open && dlg.open) {
      dlg.close();
    }
  }, [open]);

  if (!patch) return null;

  const rawDiff =
    diffResult?.unified_diff ||
    `/* CSS Patch */\n${formatReadableCss(patch.css_patch)}\n\n/* JS Patch */\n${patch.js_patch}`;
  const displayedDiff = formatReadableDiff(rawDiff);

  const handleGenerateSourceDiff = async () => {
    if (loadingDiff) return;
    setError(null);
    if (mode === "connected" && (!selectedVcsId || !repo.trim())) {
      setError("Select a connected provider and repository first.");
      return;
    }
    if (mode === "github" && !repo.trim()) {
      setError("Enter a GitHub repository in owner/repo format.");
      return;
    }
    if (mode === "paste" && !pastedCode.trim()) {
      setError("Paste your HTML, JSX, or TSX component code first.");
      return;
    }
    const requestKey = changeKey;
    setLoadingDiff(true);
    try {
      const payload =
        mode === "paste"
          ? {
              source_code: pastedCode,
              file_path: pasteFileName.trim() || "component.tsx",
              patch,
              summary,
            }
          : mode === "connected"
            ? {
                vcs_connection_id: selectedVcsId,
                repo: repo.trim(),
                base_branch: baseBranch.trim() || "main",
                file_path: filePath.trim() || null,
                patch,
                summary,
              }
            : mode === "github"
              ? {
                  repo: repo.trim(),
                  file_path: filePath.trim() || null,
                  patch,
                  summary,
                }
              : {
                  demo_id: demoId || "checkout",
                  patch,
                  summary,
                };

      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (mode === "connected" && user) {
        const tok = await getIdToken();
        if (tok) headers.Authorization = `Bearer ${tok}`;
      }
      const resp = await fetch("/api/pr/diff", {
        method: "POST",
        headers,
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(apiErrorText(data, "Failed to generate source diff."));
      if (changeKeyRef.current !== requestKey) {
        setError("The patch or the target changed while Gemini worked. Generate the source diff again.");
        return;
      }
      setDiffResult(data);
    } catch (err: any) {
      setError(err.message || "Error generating source diff.");
    } finally {
      setLoadingDiff(false);
    }
  };

  const handleCreatePR = async () => {
    if (creatingPR) return;
    if (!diffResult) {
      setError("Generate the source diff first before opening a Pull Request.");
      return;
    }
    setError(null);
    setCreatingPR(true);
    try {
      const headers: Record<string, string> = { "Content-Type": "application/json" };
      if (mode === "connected" && user) {
        const tok = await getIdToken();
        if (tok) headers.Authorization = `Bearer ${tok}`;
      }
      const resp = await fetch("/api/pr/create", {
        method: "POST",
        headers,
        body: JSON.stringify({
          repo: repo.trim(),
          github_token: mode === "connected" ? "" : githubToken.trim(),
          vcs_connection_id: mode === "connected" ? selectedVcsId : null,
          base_branch: baseBranch.trim() || "main",
          file_path: diffResult.file_path,
          patched_content: diffResult.patched_content,
          commit_message: diffResult.commit_message,
          pr_title: diffResult.pr_title,
          pr_body: diffResult.pr_body,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(apiErrorText(data, "GitHub PR creation failed."));
      setPrResult(data);
      onPRCreated(data.pr_url);
    } catch (err: any) {
      setError(err.message || "Error creating GitHub PR.");
    } finally {
      setCreatingPR(false);
    }
  };

  const copyText = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(id);
    setTimeout(() => setCopied(null), 1800);
  };

  const handleDownloadPatch = () => {
    const blob = new Blob([displayedDiff], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "wayfinder-a11y.patch";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <dialog
      ref={dialogRef}
      className="pr-dialog"
      aria-labelledby="pr-dialog-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      <div className="dialog-head">
        <h2 id="pr-dialog-title">Change the source code</h2>
        <button type="button" className="icon-btn" aria-label="Close dialog" onClick={onClose}>
          <X size={16} aria-hidden="true" />
        </button>
      </div>

      <div className="dialog-body">
        {error && (
          <div className="alert-banner" role="alert">
            <span>✕ {error}</span>
          </div>
        )}

        {prResult && (
          <div className="alert-banner" style={{ borderColor: "var(--accent-emerald)", background: "var(--accent-emerald-tint)" }}>
            <Check size={16} aria-hidden="true" />
            <span role="status">
              Pull Request #{prResult.pr_number} opened on branch <code>{prResult.branch}</code>!
            </span>
            <a
              href={prResult.pr_url}
              target="_blank"
              rel="noreferrer"
              className="btn-emerald"
              style={{ marginLeft: "auto", textDecoration: "none" }}
            >
              <ExternalLink size={14} aria-hidden="true" />
              <span>Open on GitHub</span>
            </a>
          </div>
        )}

        <div className="segmented-toggle pr-mode-tabs" role="group" aria-label="Patch target source">
          <button
            type="button"
            aria-pressed={mode === "demo"}
            onClick={() => { setMode("demo"); setError(null); }}
          >
            <FileCode2 size={13} aria-hidden="true" />
            <span>Demo page</span>
          </button>
          <button
            type="button"
            aria-pressed={mode === "paste"}
            onClick={() => { setMode("paste"); setError(null); }}
          >
            <Code2 size={13} aria-hidden="true" />
            <span>Paste code</span>
          </button>
          {user && (
            <button
              type="button"
              aria-pressed={mode === "connected"}
              onClick={() => { setMode("connected"); setError(null); }}
            >
              <GitBranch size={13} aria-hidden="true" />
              <span>Connected repository</span>
            </button>
          )}
          <button
            type="button"
            aria-pressed={mode === "github"}
            onClick={() => { setMode("github"); setError(null); }}
          >
            <GitPullRequest size={13} aria-hidden="true" />
            <span>GitHub repository</span>
          </button>
        </div>

        {mode === "connected" && (
          <div className="form-grid-single" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div className="dialog-form-grid">
              <div className="form-field">
                <label htmlFor={connId}>Connected Account (GitHub / GitLab / Bitbucket)</label>
                <select
                  id={connId}
                  className="studio-input"
                  value={selectedVcsId}
                  onChange={(e) => setSelectedVcsId(e.target.value)}
                >
                  {vcsList.length === 0 && <option value="">No accounts connected in Cabinet</option>}
                  {vcsList.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.label} ({c.provider.toUpperCase()} · @{c.account_handle})
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-field">
                <label htmlFor={repoId}>Repository</label>
                <input
                  id={repoId}
                  list="pr-connected-repos"
                  className="studio-input"
                  value={repo}
                  onChange={(e) => setRepo(e.target.value)}
                  placeholder="owner/repo or group/project"
                />
                <datalist id="pr-connected-repos">
                  {vcsRepos.map((r) => (
                    <option key={r.full_name} value={r.full_name} />
                  ))}
                </datalist>
              </div>
            </div>
            <div className="dialog-form-grid">
              <div className="form-field">
                <label htmlFor={branchId}>Base Branch</label>
                <input id={branchId} className="studio-input" value={baseBranch} onChange={(e) => setBaseBranch(e.target.value)} />
              </div>
              <div className="form-field">
                <label htmlFor={pathId}>Source File Path (optional)</label>
                <input id={pathId} className="studio-input" value={filePath} onChange={(e) => setFilePath(e.target.value)} placeholder="src/App.tsx or index.html" />
              </div>
            </div>
          </div>
        )}

        {mode === "demo" && (
          <p className="card-body">
            Gemini 4 Neon writes the same repair into the source file of this demo page (<code>{demoId || "checkout"}</code>). Then
            Wayfinder opens the changed file and checks it again.
          </p>
        )}

        {mode === "paste" && (
          <div className="form-grid-single" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div className="form-field">
              <label htmlFor={pasteFileId}>File Name (helps Gemini match HTML/JSX/TSX idioms)</label>
              <input
                id={pasteFileId}
                className="studio-input"
                value={pasteFileName}
                onChange={(e) => setPasteFileName(e.target.value)}
                placeholder="src/Checkout.tsx or index.html"
              />
            </div>
            <div className="form-field">
              <label htmlFor={pasteCodeId}>Paste Component or Page Source Code (no GitHub token needed)</label>
              <textarea
                id={pasteCodeId}
                className="studio-input mono"
                rows={7}
                value={pastedCode}
                onChange={(e) => setPastedCode(e.target.value)}
                placeholder={'<div class="pay-btn" onClick={submit}>Place Order</div>'}
                style={{ minHeight: 130, resize: "vertical", fontSize: 12, padding: 10 }}
              />
            </div>
          </div>
        )}

        {mode === "github" && (
          <div className="dialog-form-grid">
            <div className="form-field">
              <label htmlFor={repoId}>GitHub Repository (owner/repo)</label>
              <input
                id={repoId}
                className="studio-input"
                value={repo}
                onChange={(e) => setRepo(e.target.value)}
                placeholder="e.g. acme/checkout-web"
              />
            </div>
            <div className="form-field">
              <label htmlFor={pathId}>Source File Path (optional)</label>
              <input
                id={pathId}
                className="studio-input"
                value={filePath}
                onChange={(e) => setFilePath(e.target.value)}
                placeholder="e.g. src/Checkout.tsx or index.html"
              />
            </div>
          </div>
        )}

        <p className="visually-hidden" role="status">
          {loadingDiff
            ? "Gemini writes the source change."
            : creatingPR
              ? "Wayfinder opens the pull request."
              : diffResult
                ? "The source change is ready."
                : ""}
        </p>

        <div className="card-actions">
          <button
            type="button"
            className={diffResult ? "btn-secondary" : "primary-cta"}
            style={{ marginLeft: 0 }}
            aria-disabled={loadingDiff || undefined}
            onClick={handleGenerateSourceDiff}
          >
            {loadingDiff ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <GitPullRequest size={15} aria-hidden="true" />}
            <span>{loadingDiff ? "Gemini 4 Neon writes the change…" : diffResult ? "Write it again" : "Write the source change"}</span>
          </button>

          <button type="button" className="btn-secondary" onClick={() => copyText("diff", displayedDiff)}>
            {copied === "diff" ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
            <span>{copied === "diff" ? "Copied" : "Copy the change"}</span>
          </button>

          {diffResult && (
            <>
              <button type="button" className="btn-secondary" onClick={() => copyText("cmd", "git apply wayfinder-a11y.patch")}>
                {copied === "cmd" ? <Check size={14} aria-hidden="true" /> : <Terminal size={14} aria-hidden="true" />}
                <span>{copied === "cmd" ? "Copied!" : "Copy git apply"}</span>
              </button>
    
              <button type="button" className="btn-secondary" onClick={handleDownloadPatch}>
                <Download size={14} aria-hidden="true" />
                <span>Download .patch</span>
              </button>
            </>
          )}
        </div>

        <div>
          <div className="mono" style={{ fontSize: 12, color: "var(--text-muted)", marginBottom: 6 }}>
            {diffResult ? `UNIFIED GIT DIFF · ${diffResult.file_path}` : "LIVE REPAIR · CSS AND JS"}
          </div>
          {diffResult && (
            <p className="card-body" style={{ marginBottom: 8 }}>
              {diffResult.file_check ? (
                <>
                  <strong>
                    Changed file checked: {diffResult.file_check.before} → {diffResult.file_check.after} findings.
                  </strong>{" "}
                  Wayfinder opened the changed file in a browser and ran all checks again.
                  {diffResult.file_check.open_findings.length > 0 && (
                    <> Still open: <code>{diffResult.file_check.open_findings.join(", ")}</code></>
                  )}
                </>
              ) : (
                "Wayfinder did not measure this changed file. It can only open complete HTML files. Test the change before you merge it."
              )}
            </p>
          )}
          <pre className="diff-box" tabIndex={0} aria-label="Unified source code diff">
            {displayedDiff.split("\n").map((line, i) => {
              let cls = "";
              if (line.startsWith("+") && !line.startsWith("+++")) cls = "diff-line-add";
              else if (line.startsWith("-") && !line.startsWith("---")) cls = "diff-line-del";
              else if (line.startsWith("@@")) cls = "diff-line-hunk";
              return (
                <div key={i} className={cls} style={{ display: "flex", gap: 10, minWidth: "max-content" }}>
                  <span style={{ opacity: 0.42, userSelect: "none", minWidth: 28, textAlign: "right" }}>
                    {i + 1}
                  </span>
                  <span>{line}</span>
                </div>
              );
            })}
          </pre>
        </div>

        {diffResult && mode === "demo" && (
          <div className="a2ui-card">
            <h3 className="card-title">Next: your own site</h3>
            <p className="card-body">
              This demo page has no repository to change. For your own page, give Wayfinder the repository and the file. It
              writes the change and opens the pull request when you say so.
            </p>
            <div className="card-actions">
              <button type="button" className="primary-cta" style={{ marginLeft: 0 }} onClick={goToOwnRepository}>
                <GitPullRequest size={15} aria-hidden="true" />
                <span>Change my own site</span>
              </button>
            </div>
          </div>
        )}

        {diffResult && (mode === "github" || mode === "connected") && repo.trim() && (
          <div className="a2ui-card">
            <h3 className="card-title">
              {mode === "connected" ? `Open PR / MR via Connected Account (${repo})` : "Open Pull Request on GitHub"}
            </h3>
            {mode === "github" ? (
              <>
                <p className="card-body">
                  Your Personal Access Token (<code>contents:write</code> + <code>pull_requests:write</code>) is sent
                  in-memory for this single API call and never stored or logged.
                </p>
                <div className="dialog-form-grid">
                  <div className="form-field">
                    <label htmlFor={branchId}>Base Branch</label>
                    <input
                      id={branchId}
                      className="studio-input"
                      value={baseBranch}
                      onChange={(e) => setBaseBranch(e.target.value)}
                    />
                  </div>
                  <div className="form-field">
                    <label htmlFor={tokenId}>GitHub PAT (session-only)</label>
                    <input
                      id={tokenId}
                      type="password"
                      className="studio-input"
                      value={githubToken}
                      onChange={(e) => setGithubToken(e.target.value)}
                      placeholder="github_pat_..."
                    />
                  </div>
                </div>
              </>
            ) : (
              <p className="card-body">
                Uses your Cloud KMS–encrypted token on the server to open a branch and Pull / Merge Request without re-pasting credentials.
              </p>
            )}
            <div className="card-actions">
              <button
                type="button"
                className="btn-emerald"
                disabled={mode === "github" && !githubToken.trim()}
                aria-disabled={creatingPR || undefined}
                onClick={handleCreatePR}
              >
                {creatingPR ? <Loader2 size={14} className="spin" aria-hidden="true" /> : <GitPullRequest size={14} aria-hidden="true" />}
                <span>{creatingPR ? "Creating Branch & PR/MR…" : `Open PR/MR on ${repo}`}</span>
              </button>
            </div>
          </div>
        )}
      </div>
    </dialog>
  );
}
