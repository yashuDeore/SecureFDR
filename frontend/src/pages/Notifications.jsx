import { useNavigate } from "react-router";

import { Button, DataTable, PageHeader, Select } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { homeFor, P } from "../layouts/nav.js";
import { api, readError } from "../services/api.js";
import { dateTime } from "../utils/format.js";

const changed = () => window.dispatchEvent(new Event("notices-changed"));

export default function Notifications() {
  const { user, can } = useAuth();
  const go = useNavigate();
  const toast = useToast();
  const { filters, page, set } = useFilters(["unread"]);
  const query = useApi("/notifications", { ...filters, page });

  const open = async (n) => {
    try {
      if (!n.read_at) { await api.post(`/notifications/${n.id}/read`); changed(); }
      // The simulated bank has no deposit page; its work is on the bank checks page.
      if (n.fdr_id) go(can(P.fdrOwn, P.fdrAll) ? `/fdr/${n.fdr_id}` : homeFor(user));
      else query.reload();
    } catch (e) { toast(readError(e).message, "error"); }
  };
  const readAll = async () => {
    try { await api.post("/notifications/read-all"); changed(); query.reload(); }
    catch (e) { toast(readError(e).message, "error"); }
  };
  const columns = [
    { head: "Notice", cell: (n) => (
      <button type="button" onClick={() => open(n)} className="text-left hover:underline">
        <span className={`flex items-center gap-2 ${n.read_at ? "" : "font-semibold"}`}>
          {!n.read_at && <span className="size-2 shrink-0 rounded-full bg-brand"><span className="sr-only">Unread</span></span>}{n.title}
        </span>
        <span className="block text-muted">{n.body}</span>
      </button>) },
    { head: "When", cell: (n) => <span className="text-muted">{dateTime(n.created_at)}</span> },
  ];
  return (
    <>
      <PageHeader title="Notifications">
        <Select name="Show" all="All notices" value={filters.unread} onChange={(v) => set("unread", v)} options={[{ value: "true", label: "Unread only" }]} />
        <Button kind="secondary" onClick={readAll} disabled={!query.data?.items.some((n) => !n.read_at)}>Mark all as read</Button>
      </PageHeader>
      <DataTable query={query} columns={columns} page={page} onPage={(p) => set("page", String(p))}
        empty={filters.unread ? "You have read everything." : "No notices yet. You'll see decisions and maturity reminders here."} />
    </>
  );
}
