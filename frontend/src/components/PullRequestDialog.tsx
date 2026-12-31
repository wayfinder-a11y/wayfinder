import { useEffect, useId, useState, useRef } from "react";
import { Check, Code2, Copy, Download, ExternalLink, FileCode2, GitPullRequest, Loader2, Terminal, X } from "lucide-react";
import type { CreatePRResponse, PatchProposal, RunSummary, SourceDiffResponse } from "../types";

interface PullRequestDialogProps {
  open: boolean;
  onClose: () => void;
  demoId: string | null;
  patch: PatchProposal | null;
  summary: RunSummary | null;
  onPRCreated: (prUrl: string) => void;
}

type DiffMode = "demo" | "github" | "paste";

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
  const pasteFileId = useId();
  const pasteCodeId = useId();
  const tokenId = useId();
  const branchId = useId();

  const [mode, setMode] = useState<DiffMode>(demoId ? "demo" : "paste");
  const [repo, setRepo] = useState("");
  const [filePath, setFilePath] = useState("");
  const [pasteFileName, setPasteFileName] = useState("src/Checkout.tsx");
  const [pastedCode, setPastedCode] = useState("");
  const [baseBranch, setBaseBranch] = useState("main");
  const [githubToken, setGithubToken] = useState("");

  const [loadingDiff, setLoadingDiff] = useState(false);
  const [diffResult, setDiffResult] = useState<SourceDiffResponse | null>(null);
  const [creatingPR, setCreatingPR] = useState(false);
  const [prResult, setPrResult] = useState<CreatePRResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);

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

  const displayedDiff =
    diffResult?.unified_diff ||
    patch.unified_diff ||
    `/* CSS Patch */\n${patch.css_patch}\n\n/* JS Patch */\n${patch.js_patch}`;

  const handleGenerateSourceDiff = async () => {
    setError(null);
    if (mode === "github" && !repo.trim()) {
      setError("Enter a GitHub repository in owner/repo format.");
      return;
    }
    if (mode === "paste" && !pastedCode.trim()) {
      setError("Paste your HTML, JSX, or TSX component code first.");
      return;
    }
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

      const resp = await fetch("/api/pr/diff", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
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

        <div className="segmented-toggle" role="group" aria-label="Patch target source" style={{ alignSelf: "flex-start" }}>
          <button
            type="button"
            aria-pressed={mode === "demo"}
            onClick={() => { setMode("demo"); setError(null); }}
          >
            <FileCode2 size={13} aria-hidden="true" />
            <span>Demo Source</span>
          </button>
          <button
            type="button"
            aria-pressed={mode === "paste"}
            onClick={() => { setMode("paste"); setError(null); }}
          >
            <Code2 size={13} aria-hidden="true" />
            <span>Paste Code</span>
          </button>
          <button
            type="button"
            aria-pressed={mode === "github"}
            onClick={() => { setMode("github"); setError(null); }}
          >
            <GitPullRequest size={13} aria-hidden="true" />
            <span>GitHub Repo</span>
          </button>
        </div>

        {mode === "demo" && (
          <p className="card-body">
            Generate a line-accurate unified <code>git diff</code> against the current demo source file (
            <code>{demoId || "checkout"}</code>) using Gemini 4 Neon.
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

        <div className="card-actions">
          <button
            type="button"
            className="primary-cta"
            style={{ marginLeft: 0 }}
            disabled={loadingDiff}
            onClick={handleGenerateSourceDiff}
          >
            {loadingDiff ? <Loader2 size={15} aria-hidden="true" /> : <GitPullRequest size={15} aria-hidden="true" />}
            <span>{loadingDiff ? "Gemini 4 Neon generating diff…" : "Generate Source Code Diff"}</span>
          </button>

          <button type="button" className="btn-secondary" onClick={() => copyText("diff", displayedDiff)}>
            {copied === "diff" ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
            <span>{copied === "diff" ? "Copied!" : "Copy Patch"}</span>
          </button>

          <button type="button" className="btn-secondary" onClick={() => copyText("cmd", "git apply wayfinder-a11y.patch")}>
            {copied === "cmd" ? <Check size={14} aria-hidden="true" /> : <Terminal size={14} aria-hidden="true" />}
            <span>{copied === "cmd" ? "Copied!" : "Copy git apply"}</span>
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
                <div key={i} className={cls} style={{ display: "flex", gap: 10 }}>
                  <span style={{ opacity: 0.42, userSelect: "none", minWidth: 28, textAlign: "right" }}>
                    {i + 1}
                  </span>
                  <span>{line}</span>
                </div>
              );
            })}
          </pre>
        </div>

        {diffResult && mode === "github" && repo.trim() && (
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
