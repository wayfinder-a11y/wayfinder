import { useEffect, useId, useRef, useState } from "react";
import { Check, Copy, Download, ExternalLink, GitPullRequest, Loader2, X } from "lucide-react";
import type { CreatePRResponse, PatchProposal, RunSummary, SourceDiffResponse } from "../types";

interface PullRequestDialogProps {
  open: boolean;
  onClose: () => void;
  demoId: string | null;
  patch: PatchProposal | null;
  summary: RunSummary | null;
  onPRCreated: (prUrl: string) => void;
}

export function PullRequestDialog({
  open,
  onClose,
  demoId,
  patch,
  summary,
  onPRCreated,
}: PullRequestDialogProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const repoId = useId();
  const pathId = useId();
  const tokenId = useId();
  const branchId = useId();

  const [repo, setRepo] = useState("");
  const [filePath, setFilePath] = useState("");
  const [baseBranch, setBaseBranch] = useState("main");
  const [githubToken, setGithubToken] = useState("");

  const [loadingDiff, setLoadingDiff] = useState(false);
  const [diffResult, setDiffResult] = useState<SourceDiffResponse | null>(null);
  const [creatingPR, setCreatingPR] = useState(false);
  const [prResult, setPrResult] = useState<CreatePRResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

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

  const displayedDiff = diffResult?.unified_diff || patch.unified_diff || `/* CSS Patch */\n${patch.css_patch}\n\n/* JS Patch */\n${patch.js_patch}`;

  const handleGenerateSourceDiff = async () => {
    setError(null);
    setLoadingDiff(true);
    try {
      const resp = await fetch("/api/pr/diff", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          demo_id: repo.trim() ? null : demoId || "checkout",
          repo: repo.trim() || null,
          file_path: filePath.trim() || null,
          patch,
          summary,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "Failed to generate source diff.");
      setDiffResult(data);
    } catch (err: any) {
      setError(err.message || "Error generating source diff.");
    } finally {
      setLoadingDiff(false);
    }
  };

  const handleCreatePR = async () => {
    if (!diffResult) {
      setError("Generate the source diff first before opening a Pull Request.");
      return;
    }
    setError(null);
    setCreatingPR(true);
    try {
      const resp = await fetch("/api/pr/create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          repo: repo.trim(),
          github_token: githubToken.trim(),
          base_branch: baseBranch.trim() || "main",
          file_path: diffResult.file_path,
          patched_content: diffResult.patched_content,
          commit_message: diffResult.commit_message,
          pr_title: diffResult.pr_title,
          pr_body: diffResult.pr_body,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "GitHub PR creation failed.");
      setPrResult(data);
      onPRCreated(data.pr_url);
    } catch (err: any) {
      setError(err.message || "Error creating GitHub PR.");
    } finally {
      setCreatingPR(false);
    }
  };

  const handleCopyDiff = async () => {
    await navigator.clipboard.writeText(displayedDiff);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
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
        <h2 id="pr-dialog-title">Source Code Patch &amp; GitHub Pull Request</h2>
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
            <span>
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

        <p className="card-body">
          Leave Repository blank to generate a line-accurate unified <code>git diff</code> against the current demo
          source file, or enter any GitHub repository (<code>owner/repo</code>) to map this fix onto your codebase and
          open a PR.
        </p>

        <div className="dialog-form-grid">
          <div className="form-field">
            <label htmlFor={repoId}>GitHub Repository (optional, owner/repo)</label>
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

        <div className="card-actions">
          <button type="button" className="primary-cta" style={{ marginLeft: 0 }} disabled={loadingDiff} onClick={handleGenerateSourceDiff}>
            {loadingDiff ? <Loader2 size={15} aria-hidden="true" /> : <GitPullRequest size={15} aria-hidden="true" />}
            <span>{loadingDiff ? "Gemini 4 Neon generating diff…" : "Generate Source Code Diff"}</span>
          </button>

          <button type="button" className="btn-secondary" onClick={handleCopyDiff}>
            {copied ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
            <span>{copied ? "Copied!" : "Copy Patch"}</span>
          </button>

          <button type="button" className="btn-secondary" onClick={handleDownloadPatch}>
            <Download size={14} aria-hidden="true" />
            <span>Download .patch</span>
          </button>
        </div>

        <div>
          <div className="mono" style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 6 }}>
            {diffResult ? `UNIFIED GIT DIFF · ${diffResult.file_path}` : "VERIFIED RUNTIME PATCH PREVIEW"}
          </div>
          <pre className="diff-box" aria-label="Unified source code diff">
            {displayedDiff.split("\n").map((line, i) => {
              let cls = "";
              if (line.startsWith("+") && !line.startsWith("+++")) cls = "diff-line-add";
              else if (line.startsWith("-") && !line.startsWith("---")) cls = "diff-line-del";
              else if (line.startsWith("@@")) cls = "diff-line-hunk";
              return (
                <div key={i} className={cls}>
                  {line}
                </div>
              );
            })}
          </pre>
        </div>

        {diffResult && repo.trim() && (
          <div className="a2ui-card">
            <h3 className="card-title">Open Pull Request on GitHub</h3>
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
            <div className="card-actions">
              <button
                type="button"
                className="btn-emerald"
                disabled={creatingPR || !githubToken.trim()}
                onClick={handleCreatePR}
              >
                {creatingPR ? <Loader2 size={14} aria-hidden="true" /> : <GitPullRequest size={14} aria-hidden="true" />}
                <span>{creatingPR ? "Creating Branch & PR…" : `Open PR on ${repo}`}</span>
              </button>
            </div>
          </div>
        )}
      </div>
    </dialog>
  );
}
