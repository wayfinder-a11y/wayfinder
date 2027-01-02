/** The message of a failed API answer. FastAPI sends a text, or a list when a field has a wrong value. */
export function apiErrorText(data: any, fallback: string): string {
  const detail = data?.detail;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail) && detail.length) {
    const lines = detail.map((d) => {
      const field = Array.isArray(d?.loc) ? String(d.loc[d.loc.length - 1]).replace(/_/g, " ") : "";
      return field ? `${field}: ${d.msg}` : String(d?.msg ?? "");
    });
    return `Check these values. ${lines.filter(Boolean).join(". ")}`;
  }
  return fallback;
}
