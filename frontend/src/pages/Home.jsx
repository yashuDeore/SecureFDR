import { useEffect } from "react";
import { Link } from "react-router";

import dashboard from "../assets/dashboard.webp";
import { buttonClass } from "../components/ui.jsx";
import SiteLayout from "../layouts/SiteLayout.jsx";

const ROLES = [
  ["College", "Submits deposits with their receipts, follows each check, and asks for renewal or release."],
  ["Verification officer", "Compares the receipt with the form, asks the bank, then approves or rejects."],
  ["Bank desk (simulated)", "Confirms whether the details on a receipt match its records."],
  ["Super administrator", "Manages accounts, watches security alerts and checks the audit log. Cannot approve deposits."],
];

const STEPS = [
  ["Submit", "The college fills in the deposit and uploads the receipt."],
  ["Compare", "The system reads the receipt and marks every detail that differs from the form."],
  ["Verify", "The bank desk replies, and an officer decides. Nothing is approved automatically."],
  ["Track", "Reminders arrive 90, 30 and 7 days before the deposit matures."],
];

const ATTACKS = [
  ["Changes the address to open another college's deposit", "The page says it does not exist, and administrators get an alert."],
  ["Signs in with a stolen password", "With two-step sign-in on, they also need a code from the owner's phone."],
  ["Keeps guessing a password", "Attempts are limited, and the account locks."],
  ["Copies someone's session", "The key that keeps it open works only once. A second use ends the session."],
  ["Uploads a disguised file", "The name, type and content of the file must all agree."],
  ["Approves their own deposit", "A college, an officer and the bank desk must each act from their own account."],
  ["Rewrites the audit log", "The database refuses changes, and a tamper check shows any entry that no longer fits."],
];

const wrap = "mx-auto max-w-6xl px-5 sm:px-8";
const heading = "text-3xl font-semibold tracking-tight";

export default function Home() {
  useEffect(() => { document.title = "SecureFDR: fixed deposit receipts, verified and tracked"; }, []);
  return (
    <SiteLayout>
      <section className="bg-paper bg-no-repeat bg-linear-to-b from-navy-950 from-70% to-paper to-70% text-white">
        <div className={`${wrap} pt-16 sm:pt-24`}>
          <h1 className="max-w-3xl text-4xl font-semibold leading-tight tracking-tight sm:text-6xl">Every institutional deposit, accounted for.</h1>
          <p className="mt-6 max-w-xl text-lg text-navy-200">Colleges submit their fixed deposit receipts. Officers verify, renew and release them. Every step is protected and recorded.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/login" className={`${buttonClass()} px-5 py-3`}>Sign in</Link>
            <a href="#security" className="rounded-md border border-navy-200 px-5 py-3 text-sm font-semibold hover:bg-navy-800">See how it is protected</a>
          </div>
          <img src={dashboard} alt="The dashboard: value of current deposits, a chart of upcoming maturities and deposits by status, with invented data"
            width="967" height="620" className="mt-14 h-auto w-full rounded-lg border border-line shadow-xl" />
        </div>
      </section>

      <section id="features" className={`${wrap} scroll-mt-16 py-20`}>
        <h2 className={heading}>Four roles, each with its own limits</h2>
        <dl className="mt-10 grid gap-x-12 gap-y-8 sm:grid-cols-2">
          {ROLES.map(([name, text]) => (
            <div key={name} className="border-t-2 border-brand pt-4">
              <dt className="text-lg font-semibold">{name}</dt>
              <dd className="mt-1 text-muted">{text}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section id="how-it-works" className="scroll-mt-16 border-y border-line bg-white py-20">
        <div className={wrap}>
          <h2 className={heading}>From receipt to verified deposit</h2>
          <ol className="mt-10 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map(([name, text], i) => (
              <li key={name}>
                <span aria-hidden className="grid size-9 place-items-center rounded-full bg-navy-900 font-semibold text-white">{i + 1}</span>
                <h3 className="mt-4 text-lg font-semibold">{name}</h3>
                <p className="mt-1 text-muted">{text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section id="security" className={`${wrap} scroll-mt-16 py-20`}>
        <h2 className={heading}>What happens when someone attacks</h2>
        <p className="mt-3 max-w-2xl text-muted">Each protection answers a specific kind of attack.</p>
        <table className="mt-10 w-full text-left">
          <thead className="sr-only sm:not-sr-only">
            <tr className="border-b border-line text-sm text-muted">
              <th scope="col" className="w-1/2 py-3 pr-8 font-medium">If someone…</th>
              <th scope="col" className="py-3 font-medium">SecureFDR's answer</th>
            </tr>
          </thead>
          <tbody>
            {ATTACKS.map(([attack, answer]) => (
              <tr key={attack} className="block border-b border-line py-4 sm:table-row sm:py-0">
                <th scope="row" className="block font-semibold sm:table-cell sm:py-5 sm:pr-8 sm:align-top">{attack}</th>
                <td className="mt-1 block text-muted sm:table-cell sm:py-5 sm:align-top">{answer}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </SiteLayout>
  );
}
