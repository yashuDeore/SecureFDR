import { Link } from "react-router";

import { CheckBadge } from "../components/Review.jsx";
import { Badge, DataTable, PageHeader, SearchBox, Select } from "../components/ui.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { dateTime, money } from "../utils/format.js";

const COLUMNS = [
  { head: "Receipt", cell: ({ fdr: f }) => <Link to={`/fdr/${f.id}`} className="whitespace-nowrap font-semibold text-brand hover:underline">{f.fdr_code}</Link> },
  { head: "Institution", cell: ({ fdr: f }) => f.institution.name },
  { head: "Bank", cell: ({ fdr: f }) => <>{f.bank_name}<span className="block text-muted">{f.reference_number}</span></> },
  { head: "Amount", right: true, cell: ({ fdr: f }) => money(f.amount) },
  { head: "Submitted", cell: ({ fdr: f }) => dateTime(f.submitted_at) },
  { head: "Status", cell: ({ fdr: f, reviewer, bank_check: c }) => <><Badge value={f.verification_status} />{reviewer && <span className="my-1 block text-muted">{reviewer.full_name}</span>}{c && <CheckBadge check={c} />}</> },
];

export default function VerificationQueue() {
  const { filters, page, set } = useFilters(["search", "verification_status"]);
  const query = useApi("/verifications/pending", { ...filters, page });
  return (
    <>
      <PageHeader title="Verification queue" />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchBox value={filters.search} onChange={(v) => set("search", v)} placeholder="Search bank or receipt number" />
        <Select name="Status" all="All waiting" options={["pending_verification", "under_review"]} value={filters.verification_status} onChange={(v) => set("verification_status", v)} />
      </div>
      <DataTable query={query} columns={COLUMNS} page={page} onPage={(p) => set("page", String(p))} rowKey={(r) => r.fdr.id}
        empty={filters.search || filters.verification_status ? "Nothing waiting matches these filters." : "Nothing is waiting for verification."} />
    </>
  );
}
