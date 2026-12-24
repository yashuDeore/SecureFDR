import { Plus } from "lucide-react";
import { Link } from "react-router";

import MaturityChart from "../components/MaturityChart.jsx";
import { Badge, buttonClass, Card, LoadError, PageHeader, Spinner } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { P } from "../layouts/nav.js";
import { money, timeLeft } from "../utils/format.js";

const MATURITY = [["matured", "Already matured"], ["within_7_days", "Within 7 days"], ["within_30_days", "8 to 30 days"], ["within_90_days", "31 to 90 days"], ["later", "After 90 days"]];

const Figure = ({ to, value, children }) => (
  <Link to={to} className="block border-l-2 border-line pl-4 hover:border-brand">
    <span className="block text-2xl font-semibold tabular-nums">{value}</span><span className="text-sm text-muted">{children}</span>
  </Link>
);

export default function Dashboard() {
  const { user, can } = useAuth();
  const summary = useApi("/dashboard/summary");
  const analytics = useApi("/dashboard/analytics");
  const recent = useApi("/fdr", { page_size: 6 });
  const failed = [summary, analytics, recent].find((q) => q.error);
  if (failed) return <Card><LoadError error={failed.error} retry={() => { summary.reload(); analytics.reload(); recent.reload(); }} /></Card>;
  if (!summary.data || !analytics.data || !recent.data) return <Spinner />;

  const s = summary.data;
  const statuses = Object.entries(s.by_status).filter(([, n]) => n);
  return (
    <>
      <PageHeader title={user.institution?.name ?? "All institutions"}>
        {can(P.fdrCreate) && <Link to="/fdr/new" className={buttonClass()}><Plus size={16} aria-hidden />Add FDR</Link>}
      </PageHeader>

      <Card className="mb-6 flex flex-wrap items-center gap-x-12 gap-y-6 p-6">
        <div className="min-w-0">
          <p className="text-sm text-muted">Value of current deposits</p>
          <p className="break-words text-4xl font-semibold tabular-nums">{money(s.total_amount)}</p>
        </div>
        <Figure to="/fdr" value={s.total_fdrs}>Receipts</Figure>
        <Figure to={can(P.verify) ? "/verifications" : "/fdr?verification_status=pending_verification"} value={s.by_status.pending_verification}>Awaiting verification</Figure>
        {s.institutions != null && <Figure to="/institutions" value={s.institutions}>Active institutions</Figure>}
        {s.users != null && <Figure to="/users" value={s.users}>Active users</Figure>}
        {s.security_alerts_24h != null && <Figure to="/security/events?severity=high" value={s.security_alerts_24h}>High or critical alerts, 24 hours</Figure>}
      </Card>

      <div className="grid items-start gap-6 lg:grid-cols-3">
        <Card className="p-6 lg:col-span-2">
          <h2 className="mb-4 text-lg font-semibold">Value maturing in the next 12 months</h2>
          <MaturityChart points={analytics.data.maturing_by_month} />
        </Card>
        <Card className="p-6">
          <h2 className="mb-3 text-lg font-semibold">Time to maturity</h2>
          <dl className="divide-y divide-line text-sm">
            {MATURITY.map(([key, text]) => (
              <div key={key} className="flex justify-between py-2.5">
                <dt>{text}</dt><dd className={`font-semibold tabular-nums ${key === "matured" && s.maturity[key] ? "text-red-700" : ""}`}>{s.maturity[key]}</dd>
              </div>
            ))}
          </dl>
          <h2 className="mb-3 mt-6 text-lg font-semibold">By status</h2>
          {statuses.length === 0 ? <p className="text-sm text-muted">No receipts yet.</p> : (
            <ul className="space-y-2 text-sm">
              {statuses.map(([status, n]) => <li key={status}><Link to={`/fdr?verification_status=${status}`} className="flex justify-between hover:underline"><Badge value={status} /><span className="font-semibold tabular-nums">{n}</span></Link></li>)}
            </ul>
          )}
        </Card>
        <Card className="lg:col-span-3">
          <h2 className="border-b border-line px-6 py-4 text-lg font-semibold">Latest receipts</h2>
          {recent.data.items.length === 0 ? <p className="p-8 text-center text-sm text-muted">{can(P.fdrCreate) ? "Add your first FDR to see it here." : "Submitted receipts will appear here."}</p> : (
            <ul className="divide-y divide-line">
              {recent.data.items.map((f) => (
                <li key={f.id}><Link to={`/fdr/${f.id}`} className="flex flex-wrap items-center gap-x-6 gap-y-1 px-6 py-3 text-sm hover:bg-paper">
                  <span className="min-w-48 flex-1"><span className="font-semibold">{f.bank_name}</span> <span className="text-muted">{f.reference_number}</span>
                    {!user.institution && <span className="block text-muted">{f.institution.name}</span>}</span>
                  <span className="tabular-nums">{money(f.amount)}</span><span className="w-36 text-muted">{timeLeft(f.maturity_date)}</span><Badge value={f.admin_status ?? f.verification_status} />
                </Link></li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
