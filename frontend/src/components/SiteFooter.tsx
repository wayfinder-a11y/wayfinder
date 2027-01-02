import { WayfinderLogo } from "../components/WayfinderLogo";
import type { RoutePath } from "../components/StudioHeader";

interface SiteFooterProps {
  onNavigate: (path: RoutePath) => void;
}

export function SiteFooter({ onNavigate }: SiteFooterProps) {
  const go = (e: React.MouseEvent<HTMLAnchorElement>, path: RoutePath) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    onNavigate(path);
  };

  return (
    <footer className="site-footer">
      <div className="site-footer-inner">
        <div className="footer-brand">
          <WayfinderLogo size={26} />
          <div>
            <strong>Wayfinder</strong>
            <p>An entry for the hackathon “Build the future with the Gemini API”. Open source (AGPLv3).</p>
          </div>
        </div>

        <nav className="footer-links" aria-label="Footer">
          <a href="/" onClick={(e) => go(e, "/")}>Home</a>
          <a href="/studio" onClick={(e) => go(e, "/studio")}>Studio</a>
          <a href="/how-it-works" onClick={(e) => go(e, "/how-it-works")}>How it works</a>
          <a href="/impact" onClick={(e) => go(e, "/impact")}>Impact</a>
          <a href="/extension" onClick={(e) => go(e, "/extension")}>Extension</a>
          <a href="/cabinet" onClick={(e) => go(e, "/cabinet")}>My sites</a>
          <a href="/brand" onClick={(e) => go(e, "/brand")}>Brand</a>
          <a href="https://github.com/wayfinder-a11y/wayfinder" target="_blank" rel="noreferrer">Source code</a>
        </nav>
      </div>
    </footer>
  );
}
