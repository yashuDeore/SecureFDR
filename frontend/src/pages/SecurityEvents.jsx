import { ArrowLeft } from "lucide-react";
import { Link } from "react-router";

import { Badge, DataTable, PageHeader, Select } from "../components/ui.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { dateTime, label } from "../utils/format.js";
import { DateRange, dayRange, Detail } from "./AuditLogs.jsx";

export default function SecurityEvents() {
  const { filters, page, set } = useFilters(["severity", "category", "from", "to"]);
  const query = useApi("/security/events", { severity: filters.severity, category: filters.category, ...dayRange(filters), page });
  const columns = [
    { head: "Time", cell: (e) => <span className="whitespace-nowrap">{dateTime(e.created_at)}</span> },
    { head: "Severity", cell: (e) => <Badge value={e.severity} /> },
    { head: "Event", cell: (e) => <><span className="font-medium">{label(e.event_type)}</span><Detail value={e.detail} /></> },
    { head: "Category", cell: (e) => label(e.category) },
    { head: "Request", cell: (e) => <span className="break-all font-mono text-xs">{e.request_line}</span> },
    { head: "IP address", cell: (e) => e.ip },
  ];
  return (
    <>
      <PageHeader title="Security events" back={<Link to="/security" className="mb-1 inline-flex items-center gap-1 text-sm font-medium text-brand hover:underline"><ArrowLeft size={14} aria-hidden />Security monitoring</Link>} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Select name="Severity" all="Any severity" options={["low", "medium", "high", "critical"]} value={filters.severity} onChange={(v) => set("severity", v)} />
        <Select name="Category" all="Any category" options={["authentication", "authorization", "session", "rate_limit", "document", "privileged"]} value={filters.category} onChange={(v) => set("category", v)} />
        <DateRange filters={filters} set={set} />
      </div>
      <DataTable query={query} columns={columns} page={page} onPage={(p) => set("page", String(p))} empty="No events match." />
    </>
  );
}
