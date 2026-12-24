import { Download } from "lucide-react";
import { useState } from "react";

import { Button, Card, LoadError, PageHeader, Select, Spinner } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { downloadReport, readError } from "../services/api.js";
import { money } from "../utils/format.js";

export default function Reports() {
  const { user } = useAuth();
  const toast = useToast();
  const { filters, set } = useFilters(["by", "verification_status", "admin_status", "matures_from", "matures_to"]);
  const { by: chosen, ...rest } = filters;
  const by = user.institution ? "bank" : chosen || "institution";
  const { data, error, loading, reload } = useApi("/reports/fdr", { ...rest, by });
  const [busy, setBusy] = useState(null);
  const download = async (id) => {
    setBusy(id ?? "all");
    try { await downloadReport({ ...rest, institution_id: id }); }
    catch (e) { toast(readError(e).message, "error"); }
    finally { setBusy(null); }
  };
  const byInstitution = by === "institution";
  const total = (key) => data.rows.reduce((sum, r) => sum + Number(r[key]), 0);
  const heads = ["Receipts", "Current value", "Verified", "Waiting", "Matured"];
  const cells = (r) => [r.receipts, money(r.current_amount), r.verified, r.waiting, r.matured];
  return (
    <>
      <PageHeader title="Reports">
        <Button onClick={() => download()} busy={busy === "all"} disabled={!data?.rows.length}><Download size={16} aria-hidden />Download CSV</Button>
      </PageHeader>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        {!user.institution && <Select name="Group by" all="By institution" options={[{ value: "bank", label: "By bank" }]} value={chosen} onChange={(v) => set("by", v)} />}
        <Select name="Verification" all="Any verification" options={[...(user.role === "verification_officer" ? [] : ["draft"]), "pending_verification", "under_review", "verified", "rejected"]} value={filters.verification_status} onChange={(v) => set("verification_status", v)} />
        <Select name="Deposit status" all="Any deposit status" options={["active", "expiring_soon", "matured", "renewal_pending", "release_requested", "renewed", "released"]} value={filters.admin_status} onChange={(v) => set("admin_status", v)} />
        {[["matures_from", "Matures from"], ["matures_to", "to"]].map(([key, text]) => (
          <label key={key} className="flex items-center gap-2 text-sm text-muted">{text}<input type="date" className="input w-auto" value={filters[key]} onChange={(e) => set(key, e.target.value)} /></label>
        ))}
      </div>
      <Card className="overflow-hidden" aria-busy={loading}>
        {error ? <LoadError error={error} retry={reload} /> : !data ? <Spinner /> : data.rows.length === 0 ? <p className="p-10 text-center text-sm text-muted">No receipts match.</p> : (
          <div className="relative overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-line bg-paper text-muted"><tr>
                <th scope="col" className="px-4 py-2.5 text-left font-medium">{byInstitution ? "Institution" : "Bank"}</th>
                {heads.map((h) => <th key={h} scope="col" className="whitespace-nowrap px-4 py-2.5 text-right font-medium">{h}</th>)}
                {byInstitution && <th scope="col"><span className="sr-only">Download</span></th>}
              </tr></thead>
              <tbody className="divide-y divide-line">
                {data.rows.map((r) => (
                  <tr key={r.institution_id ?? r.name}>
                    <th scope="row" className="min-w-44 px-4 py-3 text-left font-medium [overflow-wrap:anywhere]">{r.name}</th>
                    {cells(r).map((c, i) => <td key={heads[i]} className="whitespace-nowrap px-4 py-3 text-right tabular-nums">{c}</td>)}
                    {byInstitution && <td className="px-2 text-right"><Button kind="ghost" aria-label={`Download CSV for ${r.name}`} busy={busy === r.institution_id} onClick={() => download(r.institution_id)}><Download size={16} aria-hidden /></Button></td>}
                  </tr>
                ))}
              </tbody>
              {!data.more && data.rows.length > 1 && (
                <tfoot className="border-t border-line bg-paper font-semibold"><tr>
                  <th scope="row" className="px-4 py-3 text-left">Total</th>
                  {[total("receipts"), money(total("current_amount")), total("verified"), total("waiting"), total("matured")].map((c, i) => <td key={heads[i]} className="whitespace-nowrap px-4 py-3 text-right tabular-nums">{c}</td>)}
                  {byInstitution && <td />}
                </tr></tfoot>
              )}
            </table>
          </div>
        )}
      </Card>
      <p className="mt-3 text-sm text-muted">Current value leaves out renewed and released deposits.{data?.more && " Only the 200 largest are shown. The CSV has every receipt."}</p>
    </>
  );
}
