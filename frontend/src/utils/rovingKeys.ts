import type { KeyboardEvent } from "react";

const STEP: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };

/**
 * Arrow keys, Home and End for a radio group or a tab list. The group is one Tab stop:
 * the selected item has tabIndex 0, and the other items have tabIndex -1.
 * The focus moves to the new item and selects it, as in a native radio group.
 */
export function onRovingKeyDown(e: KeyboardEvent<HTMLElement>): void {
  if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
  const items = Array.from(
    e.currentTarget.querySelectorAll<HTMLElement>('[role="radio"], [role="tab"]'),
  ).filter((el) => el.getClientRects().length > 0);
  const from = items.indexOf(e.target as HTMLElement);
  if (from < 0) return;

  let to: number;
  if (e.key === "Home") to = 0;
  else if (e.key === "End") to = items.length - 1;
  else if (e.key in STEP) to = (from + STEP[e.key] + items.length) % items.length;
  else return;

  e.preventDefault();
  items[to].focus();
  items[to].scrollIntoView({ block: "nearest", inline: "nearest" });
  items[to].click();
}
