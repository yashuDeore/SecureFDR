import { ShieldCheck } from "lucide-react";
import { useState } from "react";

import { Alert, Badge, Button, DataTable, PageHeader, Select } from "../components/ui.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { api, readError } from "../services/api.js";
import { dateTime, label, localDate, ROLES } from "../utils/format.js";

const ACTIONS = ["auth.login", "auth.logout", "auth.password_change", "auth.password_reset_request", "auth.password_reset", "auth.mfa_enable", "auth.mfa_disable", "auth.mfa_backup_codes", "user.mfa_off", "settings.update", "auth.refresh_reuse", "user.create", "user.update", "user.role_change", "user.password_reset", "user.unlock",
  "institution.create", "institution.update", "fdr.create", "fdr.update", "fdr.submit", "fdr.review_start", "fdr.review_takeover", "bank_check.request", "bank_check.answer", "fdr.verify", "fdr.reject", "fdr.status_change", "renewal.request", "renewal.decide", "release.request", "release.decide", "report.download", "document.upload", "document.read", "document.download", "document.delete", "access.cross_tenant", "access.function_denied", "access.restricted_field"];

/** Turns the chosen local days into exact instants. "To" includes the whole day. */
export const dayRange = ({ from, to }) => {
  const end = to && localDate(to);
  if (end) end.setDate(end.getDate() + 1);
  return { since: from && localDate(from).toISOString(), until: end && end.toISOString() };
};
export const DateRange = ({ filters, set }) => (
  <>
    {[["from", "From"], ["to", "To"]].map(([key, text]) => (
      <label key={key} className="flex items-center gap-2 text-sm text-muted">{text}<input type="date" className="input w-auto" value={filters[key]} onChange={(e) => set(key, e.target.value)} /></label>
    ))}
  </>
);
export const Detail = ({ value }) => (
  <span className="block max-w-xs break-words [overflow-wrap:anywhere] text-muted">
    {Object.entries(value).filter(([, v]) => v != null).map(([k, v]) => `${label(k)}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join("; ")}
  </span>
);

export default function AuditLogs() {
  const { filters, page, set } = useFilters(["action", "outcome", "from", "to"]);
  const query = useApi("/audit-logs", { action: filters.action, outcome: filters.outcome, ...dayRange(filters), page });
  const [check, setCheck] = useState(null);
  const [busy, setBusy] = useState(false);
  const verify = async () => {
    setBusy(true);
    try {
      setCheck((await api.get("/audit-logs/verify")).data);
    } catch (e) {
      setCheck({ failed: readError(e).message });
    } finally {
      setBusy(false);
    }
  };
  const columns = [
    { head: "Time", cell: (a) => <span className="whitespace-nowrap">{dateTime(a.created_at)}</span> },
    { head: "Result", cell: (a) => <Badge value={a.outcome} /> },
    { head: "Action", cell: (a) => <><span className="font-medium">{label(a.action)}</span><Detail value={a.detail} /></> },
    { head: "By", cell: (a) => ROLES[a.actor_role] ?? "Not signed in" },
    { head: "IP address", cell: (a) => a.ip ?? "Command line" },
    { head: "Entry hash", cell: (a) => <span className="font-mono text-xs text-muted" title={a.entry_hash}>{a.entry_hash.slice(0, 12)}</span> },
  ];
  return (
    <>
      <PageHeader title="Audit log"><Button kind="secondary" busy={busy} onClick={verify}>{!busy && <ShieldCheck size={16} aria-hidden />}Check for tampering</Button></PageHeader>
      {check && (
        <div className="mb-4"><Alert tone={check.valid ? "info" : "error"}>
          {check.failed ?? (check.valid ? <>No changes found in {check.entries_checked} entries. Keep this code elsewhere to detect deleted entries later: <span className="select-all break-all font-mono text-xs">{check.head_hash}</span></>
            : `Entry ${check.first_invalid_id} or the one before it was changed or removed. Investigate before trusting later entries.`)}
        </Alert></div>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Select name="Action" all="Any action" options={ACTIONS} value={filters.action} onChange={(v) => set("action", v)} />
        <Select name="Result" all="Any result" options={["success", "failure", "denied"]} value={filters.outcome} onChange={(v) => set("outcome", v)} />
        <DateRange filters={filters} set={set} />
      </div>
      <DataTable query={query} columns={columns} page={page} onPage={(p) => set("page", String(p))} empty="No entries match." />
    </>
  );
}
