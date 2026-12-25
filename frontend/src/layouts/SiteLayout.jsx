import { Link } from "react-router";

import fullLogo from "../assets/logo.webp";
import { buttonClass } from "../components/ui.jsx";
import { Logo } from "./AppLayout.jsx";

const SECTIONS = [["features", "Features"], ["how-it-works", "How it works"], ["security", "Security"]];
const footerLink = "inline-block py-1 text-navy-200 hover:text-white hover:underline";

export default function SiteLayout({ children }) {
  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">Skip to content</a>
      <header className="sticky top-0 z-40 border-b border-navy-700 bg-navy-950 text-white">
        <div className="mx-auto flex max-w-6xl items-center gap-8 px-5 py-3 sm:px-8">
          <a href="#main" aria-label="SecureFDR, top of the page"><Logo /></a>
          <nav aria-label="Sections" className="hidden gap-6 text-sm font-medium md:flex">
            {SECTIONS.map(([id, text]) => <a key={id} href={`#${id}`} className="py-1 text-navy-200 hover:text-white">{text}</a>)}
          </nav>
          <Link to="/login" className={`${buttonClass("secondary")} ml-auto border-white`}>Sign in</Link>
        </div>
      </header>
      <main id="main" className="scroll-mt-20">{children}</main>
      <footer className="bg-navy-950 text-sm text-white">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-14 sm:grid-cols-2 sm:px-8 lg:grid-cols-[2fr_1fr_1fr]">
          <img src={fullLogo} alt="SecureFDR: manage, protect, verify. By YashuDeore" width="960" height="263" className="h-auto w-72 max-w-full sm:col-span-2 lg:col-span-1" />
          <nav aria-label="Project">
            <h2 className="mb-2 font-semibold">Project</h2>
            <ul>
              {SECTIONS.map(([id, text]) => <li key={id}><a href={`#${id}`} className={footerLink}>{text}</a></li>)}
              <li><Link to="/login" className={footerLink}>Sign in</Link></li>
            </ul>
          </nav>
          <div>
            <h2 className="mb-2 font-semibold">Developer</h2>
            <p className="py-1 text-navy-200">YashuDeore</p>
            <a href="https://www.linkedin.com/in/yashwardhandh15/" target="_blank" rel="noopener noreferrer" className={footerLink}>LinkedIn<span className="sr-only"> (opens in a new tab)</span></a>
          </div>
        </div>
        <p className="mx-auto max-w-6xl border-t border-navy-700 px-5 py-6 text-navy-200 sm:px-8">
          Student project. Not affiliated with AICTE or any bank. Bank checks are simulated and all data is invented.
        </p>
      </footer>
    </>
  );
}
