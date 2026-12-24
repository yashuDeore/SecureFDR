import { Link } from "react-router";

import AlertChart from "../components/AlertChart.jsx";
import { Badge, buttonClass, Card, LoadError, PageHeader, Select, Spinner } from "../components/ui.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { label } from "../utils/format.js";

const RANGES = [{ value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }];
const Figure = ({ to, value, children }) => (
  <Link to={to} className="block border-l-2 border-line pl-4 hover:border-brand">
    <span className="block text-2xl font-semibold tabular-nums">{value}</span><span className="text-sm text-muted">{children}</span>
  </Link>
);

export default function SecurityOverview() {
  const { filters, set } = useFilters(["days"]);
  const days = filters.days || "7";
  const { data: s, error, reload } = useApi("/security/summary", { days });
  return (
    <>
      <PageHeader title="Security monitoring">
        <Select name="Period" all="Last 7 days" options={RANGES} value={filters.days} onChange={(v) => set("days", v)} />
        <Link to="/security/events" className={buttonClass("secondary")}>All events</Link>
      </PageHeader>
      {error ? <Card><LoadError error={error} retry={reload} /></Card> : !s ? <Spinner /> : (
        <>
          <Card className="mb-6 flex flex-wrap gap-x-8 gap-y-6 p-6">
            <Figure to={`/security/events?severity=critical&from=${s.by_day[0].day}`} value={s.by_severity.critical}>Critical</Figure>
            <Figure to={`/security/events?severity=high&from=${s.by_day[0].day}`} value={s.by_severity.high}>High</Figure>
            <Figure to={`/security/events?category=authentication&from=${s.by_day[0].day}`} value={s.failed_logins}>Failed sign-ins</Figure>
            <Figure to={`/security/events?category=authorization&from=${s.by_day[0].day}`} value={s.refused_requests}>Refused access attempts</Figure>
            <Figure to="/users" value={s.locked_accounts}>Accounts locked now</Figure>
          </Card>
          <div className="grid items-start gap-6 lg:grid-cols-3">
            <Card className="p-6 lg:col-span-2">
              <h2 className="mb-4 text-lg font-semibold">Alerts per day</h2>
              <AlertChart days={s.by_day} />
            </Card>
            <Card className="p-6">
              <h2 className="mb-3 text-lg font-semibold">Most frequent alerts</h2>
              {s.top_events.length === 0 ? <p className="text-sm text-muted">None in this period.</p> : (
                <ul className="divide-y divide-line text-sm">
                  {s.top_events.map((e) => <li key={e.event_type + e.severity} className="flex items-center gap-2 py-2.5"><span className="min-w-0 flex-1"><span className="mb-1 block">{label(e.event_type)}</span><Badge value={e.severity} /></span><span className="w-10 text-right font-semibold tabular-nums">{e.count}</span></li>)}
                </ul>
              )}
              <h2 className="mb-3 mt-6 text-lg font-semibold">Alerts by IP address</h2>
              {s.top_addresses.length === 0 ? <p className="text-sm text-muted">None in this period.</p> : (
                <ul className="divide-y divide-line text-sm">
                  {s.top_addresses.map((a) => <li key={a.ip} className="flex justify-between gap-2 py-2.5"><span className="break-all font-mono">{a.ip}</span><span className="font-semibold tabular-nums">{a.count}</span></li>)}
                </ul>
              )}
            </Card>
          </div>
        </>
      )}
    </>
  );
}
