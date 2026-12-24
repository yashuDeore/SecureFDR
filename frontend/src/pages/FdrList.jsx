import { Plus } from "lucide-react";
import { Link } from "react-router";

import { Badge, buttonClass, DataTable, PageHeader, SearchBox, Select } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { P } from "../layouts/nav.js";
import { date, ended, money, timeLeft } from "../utils/format.js";

export default function FdrList() {
  const { user, can } = useAuth();
  const { filters, page, set } = useFilters(["search", "verification_status", "admin_status", "matures_before"]);
  const query = useApi("/fdr", { ...filters, page });
  const filtered = Object.values(filters).some(Boolean);
  const statuses = ["draft", "pending_verification", "under_review", "verified", "rejected"].filter((s) => s !== "draft" || can(P.fdrCreate, P.users));
  const columns = [
    { head: "Receipt", cell: (f) => <Link to={`/fdr/${f.id}`} className="whitespace-nowrap font-semibold text-brand hover:underline">{f.fdr_code}</Link> },
    !user.institution && { head: "Institution", cell: (f) => f.institution.name },
    { head: "Bank", cell: (f) => <>{f.bank_name}<span className="block text-muted">{f.reference_number}</span></> },
    { head: "Amount", right: true, cell: (f) => money(f.amount) },
    { head: "Matures", cell: (f) => <span className="whitespace-nowrap">{date(f.maturity_date)}{!ended(f) && <span className="block text-muted">{timeLeft(f.maturity_date)}</span>}</span> },
    { head: "Verification", cell: (f) => <Badge value={f.verification_status} /> },
    { head: "Deposit", cell: (f) => (f.admin_status ? <Badge value={f.admin_status} /> : <span className="text-muted">Not active yet</span>) },
  ].filter(Boolean);
  return (
    <>
      <PageHeader title="Fixed deposits">
        {can(P.fdrCreate) && <Link to="/fdr/new" className={buttonClass()}><Plus size={16} aria-hidden />Add FDR</Link>}
      </PageHeader>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchBox value={filters.search} onChange={(v) => set("search", v)} placeholder="Search bank, branch or receipt number" />
        <Select name="Verification status" all="Any verification status" options={statuses} value={filters.verification_status} onChange={(v) => set("verification_status", v)} />
        <label className="flex items-center gap-2 text-sm text-muted">Matures before
          <input type="date" className="input w-auto" value={filters.matures_before} onChange={(e) => set("matures_before", e.target.value)} /></label>
      </div>
      <DataTable query={query} columns={columns} page={page} onPage={(p) => set("page", String(p))}
        empty={filtered ? "No receipts match these filters." : can(P.fdrCreate) ? "No receipts yet. Add your first FDR to begin." : "No receipts have been submitted yet."} />
    </>
  );
}
