import { useId, useRef } from "react";
import { lensName } from "../lib/lensNames";
import type { SavedAuditDTO } from "../types";
import { auditDate, auditResult, shownPage } from "../utils/auditHistory";
import { useModalDialog } from "./cabinet/useModalDialog";

interface AuditAgainDialogProps {
  /** The earlier audit of the same page with the same lens, or null when the dialog is closed. */
  audit: SavedAuditDTO | null;
  onOpen: (audit: SavedAuditDTO) => void;
  onRunAgain: () => void;
  onClose: () => void;
}

export function AuditAgainDialog({ audit, onOpen, onRunAgain, onClose }: AuditAgainDialogProps) {
  const ref = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  useModalDialog(ref, audit !== null);
  const running = audit?.status === "running";
  return (
    <dialog ref={ref} className="pr-dialog auth-modal" aria-labelledby={titleId} {...({ closedby: "any" } as Record<string, string>)} onClose={onClose}>
      {audit && (
        <div className="audit-again">
          <h2 id={titleId}>{running ? "An audit of this page is in progress" : "You audited this page before"}</h2>
          <p>
            <strong>{shownPage(audit.target_url)}</strong> with the lens <strong>{lensName(audit.persona)}</strong>, {auditDate(audit.created_at)}.
          </p>
          <p>
            Result: {auditResult(audit)}
            {audit.before_issues_count !== null && `. Findings: ${audit.before_issues_count} → ${audit.after_issues_count ?? 0}`}.
          </p>
          {audit.goal && <p>Task: {audit.goal}</p>}
          <p>A new audit uses Gemini again and counts toward your daily limit.</p>
          <div className="audit-again-actions">
            <button type="button" className="primary-cta" onClick={() => onOpen(audit)}>
              {running ? "Open this audit" : "Open the saved result"}
            </button>
            <button type="button" className="btn-secondary" onClick={onRunAgain}>
              Start a new audit
            </button>
            <button type="button" className="btn-secondary" onClick={() => ref.current?.close()}>
              Cancel
            </button>
          </div>
        </div>
      )}
    </dialog>
  );
}
