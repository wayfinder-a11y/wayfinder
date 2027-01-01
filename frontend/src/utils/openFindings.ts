/** Plain words for the findings that the repair did not close. The server sends each one as "kind: selector". */
export function describeOpenFindings(findings: string[] = []): { selector: string; text: string }[] {
  return findings.map((finding) => {
    const split = finding.indexOf(": ");
    const kind = finding.slice(0, split);
    const text = kind === "uncaptioned_media" ? "needs real captions from a person" : kind.replace(/_/g, " ");
    return { selector: finding.slice(split + 2), text };
  });
}
