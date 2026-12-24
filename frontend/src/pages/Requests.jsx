import { useState } from "react";
import { Link } from "react-router";

import { Asked, DecideForm, KINDS, RequestBadge } from "../components/Requests.jsx";
import { Button, DataTable, PageHeader, Select } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { date, dateTime, money } from "../utils/format.js";

export default function Requests({ kind }) {
  const { user, can } = useAuth();
  const toast = useToast();
  const { filters, page, set } = useFilters(["status"]);
  const query = useApi(`/${kind}`, { ...filters, page });
  const [item, setItem] = useState(null);
  const name = KINDS[kind].one.toLowerCase();
  const columns = [
    { head: "Receipt", cell: (r) => <Link to={`/fdr/${r.fdr.id}`} className="whitespace-nowrap font-semibold text-brand hover:underline">{r.fdr.fdr_code}</Link> },
    !user.institution && { head: "Institution", cell: (r) => r.fdr.institution.name },
    { head: "Deposit", cell: (r) => <>{money(r.fdr.amount)}<span className="block text-muted">Matures {date(r.fdr.maturity_date)}</span></> },
    { head: "Asked for", cell: (r) => <div className="min-w-44"><Asked kind={kind} item={r} /></div> },
    { head: "Status", cell: (r) => <><RequestBadge status={r.status} /><span className="my-1 block text-muted">{dateTime(r.decided_at ?? r.created_at)}</span>
      {r.status === "pending" && can(KINDS[kind].decide) && <Button onClick={() => setItem(r)}>Decide</Button>}</> },
  ].filter(Boolean);
  return (
    <>
      <PageHeader title={`${KINDS[kind].one}s`}>
        <Select name="Status" all="Any status" value={filters.status} onChange={(v) => set("status", v)}
          options={[{ value: "pending", label: "Waiting for a decision" }, { value: "approved", label: "Approved" }, { value: "rejected", label: "Refused" }]} />
      </PageHeader>
      <DataTable query={query} columns={columns} page={page} onPage={(p) => set("page", String(p))}
        empty={filters.status ? "No requests have this status." : user.institution ? `No requests yet. To ask for a ${name}, open a verified deposit.` : "No requests yet."} />
      {item && <DecideForm kind={kind} item={item} onClose={() => setItem(null)} onDone={(m) => { setItem(null); toast(m); query.reload(); }} />}
    </>
  );
}
