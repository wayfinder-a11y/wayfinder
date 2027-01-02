import type { SavedAuditDTO } from "../types";
import { apiErrorText } from "./apiError";

/** The packed form of a saved audit: a picture is in `pictures`, and a message has only its key. */
export interface SavedMessages {
  messages: Record<string, unknown>[];
  pictures: Record<string, string>;
}

type Token = () => Promise<string | null>;

export class NotInHistory extends Error {}

async function ask(getToken: Token, path: string, init: RequestInit = {}) {
  const token = await getToken();
  if (!token) throw new Error("Sign in to see your audits.");
  const answer = await fetch(`/api/audits${path}`, { ...init, headers: { Authorization: `Bearer ${token}` } });
  const data = await answer.json().catch(() => ({}));
  if (answer.status === 404) throw new NotInHistory("This audit is not in your history.");
  if (!answer.ok) throw new Error(apiErrorText(data, "Your audits did not load. Try again."));
  return data;
}

export const listAudits = (getToken: Token): Promise<SavedAuditDTO[]> => ask(getToken, "");
export const getAudit = (getToken: Token, id: string): Promise<SavedAuditDTO> => ask(getToken, `/${encodeURIComponent(id)}`);
export const getAuditMessages = (getToken: Token, id: string): Promise<SavedMessages> => ask(getToken, `/${encodeURIComponent(id)}/messages`);
export const deleteAudit = (getToken: Token, id: string) => ask(getToken, `/${encodeURIComponent(id)}`, { method: "DELETE" });

const PICTURE_FIELDS = ["data", "before_wipe_b64", "after_wipe_b64"];

export const withPictures = ({ messages, pictures }: SavedMessages) =>
  messages.map((message) => {
    const full = { ...message };
    for (const field of PICTURE_FIELDS) if (typeof full[field] === "string") full[field] = pictures[full[field] as string] ?? null;
    return full;
  });

/** "jobvm.dev", "https://jobvm.dev/" and "HTTPS://JobVM.dev" are one page. */
export const samePage = (a: string, b: string) => pageName(a) === pageName(b);

export const pageName = (url: string) => {
  const text = url.trim();
  if (text.startsWith("/")) return text.replace(/\/+$/, "");
  try {
    const u = new URL(/^https?:\/\//i.test(text) ? text : `https://${text}`);
    return `${u.host}${u.pathname.replace(/\/+$/, "")}${u.search}`;
  } catch {
    return text;
  }
};

/** The name that the person reads. */
export const shownPage = (url: string) => (url.startsWith("/demo/") ? `Demo page ${url.slice(6)}` : pageName(url));

export const auditDate = (ms: number) => new Date(ms).toLocaleString("en-GB", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

const STATUS_WORDS: Record<string, string> = { completed: "completed", blocked: "blocked", skipped: "no repair", error: "error" };

/** "blocked → completed", or why there is no result. */
export const auditResult = (audit: SavedAuditDTO) =>
  audit.status === "complete"
    ? `${STATUS_WORDS[audit.before_status] ?? audit.before_status} → ${STATUS_WORDS[audit.after_status] ?? audit.after_status}`
    : { running: "in progress", stopped: "stopped before the end", failed: "ended with an error" }[audit.status];
