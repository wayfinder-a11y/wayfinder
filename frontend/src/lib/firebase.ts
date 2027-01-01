import { initializeApp, getApps, type FirebaseApp } from "firebase/app";
import { getAuth, type Auth } from "firebase/auth";

export interface FirebasePublicConfig {
  enabled: boolean;
  apiKey: string;
  authDomain: string;
  projectId: string;
  appId: string;
}

let cachedConfig: FirebasePublicConfig | null = null;
let cachedApp: FirebaseApp | null = null;
let cachedAuth: Auth | null = null;

export async function loadFirebaseConfig(): Promise<FirebasePublicConfig> {
  if (cachedConfig) return cachedConfig;
  try {
    const resp = await fetch("/api/firebase-config");
    if (!resp.ok) throw new Error("Config unavailable");
    const data = (await resp.json()) as FirebasePublicConfig;
    cachedConfig = data;
    return data;
  } catch {
    return { enabled: false, apiKey: "", authDomain: "", projectId: "", appId: "" };
  }
}

export async function getFirebaseAuthInstance(): Promise<{ auth: Auth | null; config: FirebasePublicConfig }> {
  const config = await loadFirebaseConfig();
  if (!config.enabled || !config.apiKey || !config.appId) {
    return { auth: null, config };
  }
  if (!cachedApp) {
    cachedApp = getApps().length
      ? getApps()[0]
      : initializeApp({
          apiKey: config.apiKey,
          authDomain: config.authDomain,
          projectId: config.projectId,
          appId: config.appId,
        });
  }
  if (!cachedAuth) {
    cachedAuth = getAuth(cachedApp);
  }
  return { auth: cachedAuth, config };
}
