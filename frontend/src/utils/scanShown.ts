/** What the server drew on the live page after a Quick Scan, or after a press on one of its cards. */
export interface ScanShown {
  /** The kind of the card, or null when the boxes of all cards are on the page. */
  kind: string | null;
  shown: number;
  away: number;
  hidden: number;
}

export function describeScanShown({ shown, away, hidden }: ScanShown): string {
  const parts: string[] = [];
  if (shown > 0) parts.push(`${shown} ${shown === 1 ? "red box is" : "red boxes are"} on the page.`);
  if (away > 0) parts.push(`${away} more ${away === 1 ? "is" : "are"} further up or down.`);
  if (hidden > 0) parts.push(`${hidden} ${hidden === 1 ? "element is" : "elements are"} hidden now. Open the menu or the window that holds ${hidden === 1 ? "it" : "them"} first.`);
  return parts.join(" ");
}
