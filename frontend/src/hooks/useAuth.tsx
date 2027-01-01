import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import {
  GoogleAuthProvider,
  createUserWithEmailAndPassword,
  onAuthStateChanged,
  signInAnonymously,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut as fbSignOut,
  type Auth,
  type User,
} from "firebase/auth";
import { getFirebaseAuthInstance } from "../lib/firebase";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  authEnabled: boolean;
  getIdToken: () => Promise<string | null>;
  signInWithGoogle: () => Promise<void>;
  signInWithEmail: (email: string, password: string) => Promise<void>;
  signUpWithEmail: (email: string, password: string) => Promise<void>;
  signInAsGuest: () => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [authInst, setAuthInst] = useState<Auth | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [authEnabled, setAuthEnabled] = useState(false);

  useEffect(() => {
    let unsub: (() => void) | null = null;
    let cancelled = false;
    getFirebaseAuthInstance()
      .then(({ auth, config }) => {
        if (cancelled) return;
        setAuthEnabled(config.enabled && Boolean(auth));
        setAuthInst(auth);
        if (!auth) {
          setLoading(false);
          return;
        }
        unsub = onAuthStateChanged(auth, (fbUser) => {
          if (cancelled) return;
          setUser(fbUser);
          setLoading(false);
        });
      })
      .catch(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
      if (unsub) unsub();
    };
  }, []);

  const getIdToken = useCallback(async (): Promise<string | null> => {
    if (!user) return null;
    try {
      return await user.getIdToken();
    } catch {
      return null;
    }
  }, [user]);

  const signInWithGoogle = useCallback(async () => {
    if (!authInst) throw new Error("Firebase Auth is not configured on this server.");
    const provider = new GoogleAuthProvider();
    await signInWithPopup(authInst, provider);
  }, [authInst]);

  const signInWithEmail = useCallback(
    async (email: string, password: string) => {
      if (!authInst) throw new Error("Firebase Auth is not configured on this server.");
      await signInWithEmailAndPassword(authInst, email.trim(), password);
    },
    [authInst],
  );

  const signUpWithEmail = useCallback(
    async (email: string, password: string) => {
      if (!authInst) throw new Error("Firebase Auth is not configured on this server.");
      await createUserWithEmailAndPassword(authInst, email.trim(), password);
    },
    [authInst],
  );

  const signInAsGuest = useCallback(async () => {
    if (!authInst) throw new Error("Firebase Auth is not configured on this server.");
    await signInAnonymously(authInst);
  }, [authInst]);

  const signOut = useCallback(async () => {
    if (!authInst) return;
    await fbSignOut(authInst);
  }, [authInst]);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        authEnabled,
        getIdToken,
        signInWithGoogle,
        signInWithEmail,
        signUpWithEmail,
        signInAsGuest,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside <AuthProvider>");
  }
  return ctx;
}
