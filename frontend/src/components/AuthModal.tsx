import { useEffect, useId, useRef, useState } from "react";
import { Loader2, Lock, Sparkles, X } from "lucide-react";
import { useAuth } from "../hooks/useAuth";

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess?: () => void;
}

export function AuthModal({ open, onClose, onSuccess }: AuthModalProps) {
  const { authEnabled, signInWithEmail, signUpWithEmail, signInWithGoogle, signInAsGuest } = useAuth();
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  const emailId = useId();
  const passId = useId();

  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      setError(null);
      dlg.showModal();
    } else if (!open && dlg.open) {
      dlg.close();
    }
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

  const friendlyError = (err: unknown): string => {
    const raw = err instanceof Error ? err.message : String(err);
    if (raw.includes("operation-not-allowed") || raw.includes("configuration-not-found")) {
      return "This sign-in provider isn't enabled yet in Firebase Console. Try Email/Password or Instant Guest Cabinet!";
    }
    if (raw.includes("invalid-credential") || raw.includes("wrong-password") || raw.includes("user-not-found")) {
      return "Email or password did not match. Double-check or switch to Create Account.";
    }
    if (raw.includes("email-already-in-use")) {
      return "An account with this email already exists — switch to Sign In.";
    }
    if (raw.includes("weak-password")) {
      return "Please use a password with at least 6 characters.";
    }
    return raw.replace("Firebase: ", "");
  };

  const runAction = async (fn: () => Promise<void>) => {
    if (busy) return;
    setError(null);
    setBusy(true);
    try {
      await fn();
      dialogRef.current?.close();
      onSuccess?.();
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError("Enter both your email address and password.");
      return;
    }
    void runAction(() => (mode === "signin" ? signInWithEmail(email, password) : signUpWithEmail(email, password)));
  };

  return (
    <dialog
      ref={dialogRef}
      className="pr-dialog auth-modal"
      aria-labelledby={titleId}
      {...({ closedby: "any" } as Record<string, string>)}
      onClose={(e) => {
        e.currentTarget.returnValue = "";
        onClose();
      }}
    >
      <div className="dialog-head">
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Lock size={16} aria-hidden="true" style={{ color: "var(--accent-cobalt)" }} />
          <h2 id={titleId}>{mode === "signin" ? "Sign In to Private Cabinet" : "Create Private Cabinet"}</h2>
        </div>
        <button
          type="button"
          className="icon-btn"
          aria-label="Close sign-in dialog"
          onClick={() => dialogRef.current?.close()}
        >
          <X size={16} aria-hidden="true" />
        </button>
      </div>

      <div className="dialog-body">
        <p className="card-body">
          All public tools work with zero login. Sign in only to save websites, store{" "}
          <strong>Cloud KMS–encrypted auth details</strong>, and connect GitHub, GitLab, or Bitbucket repos.
        </p>

        {!authEnabled && (
          <div className="alert-banner warn" role="alert">
            <span>Firebase Auth is not configured on this server yet.</span>
          </div>
        )}

        {error && (
          <div className="alert-banner" role="alert">
            <span>{error}</span>
          </div>
        )}

        <button
          type="button"
          className="btn-emerald"
          style={{ width: "100%", justifyContent: "center", minHeight: 42 }}
          disabled={!authEnabled}
          aria-disabled={busy || undefined}
          onClick={() => void runAction(signInAsGuest)}
        >
          {busy ? <Loader2 size={15} className="spin" aria-hidden="true" /> : <Sparkles size={15} aria-hidden="true" />}
          <span>Try Instant Guest Cabinet (1 Click)</span>
        </button>

        <button
          type="button"
          className="btn-secondary"
          style={{ width: "100%", justifyContent: "center", minHeight: 40 }}
          disabled={!authEnabled}
          aria-disabled={busy || undefined}
          onClick={() => void runAction(signInWithGoogle)}
        >
          <span>Continue with Google</span>
        </button>

        <div className="auth-divider"><span>or with email</span></div>

        <form onSubmit={handleSubmit} className="auth-panel">
          <div className="form-field">
            <label htmlFor={emailId}>Email Address</label>
            <input
              id={emailId}
              type="email"
              className="studio-input"
              autoComplete="email"
              placeholder="you@company.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="form-field">
            <label htmlFor={passId}>Password</label>
            <input
              id={passId}
              type="password"
              className="studio-input"
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
              placeholder="Minimum 6 characters"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <button
            type="submit"
            className="primary-cta"
            style={{ width: "100%", justifyContent: "center", minHeight: 42 }}
            disabled={!authEnabled}
            aria-disabled={busy || undefined}
          >
            <span>{mode === "signin" ? "Sign In" : "Create Account"}</span>
          </button>
        </form>

        <button
          type="button"
          className="link-inline-btn"
          onClick={() => {
            setMode((m) => (m === "signin" ? "signup" : "signin"));
            setError(null);
          }}
        >
          {mode === "signin" ? "Need an account? Create one" : "Already have an account? Sign in"}
        </button>
      </div>
    </dialog>
  );
}
