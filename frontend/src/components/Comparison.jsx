import { CircleHelp, Check, TriangleAlert } from "lucide-react";
import { useState } from "react";

import { useToast } from "../context/ToastContext.jsx";
import { api, readError } from "../services/api.js";
import { date, money } from "../utils/format.js";
import { FIELDS } from "./Review.jsx";
import { Alert, Button, Card } from "./ui.jsx";

const show = (field, value) => {
  if (value == null) return "Not given";
  if (field === "amount") return money(value);
  if (field.endsWith("_date")) return date(value);
  return field === "interest_rate" ? `${Number(value)}%` : value;
};
const PROBLEM = {
  failed: "This file could not be read. It may be damaged or protected by a password. Compare it yourself.",
  unavailable: "This is a photo or scan, and reading those is not set up on this server. Compare it yourself.",
};

/** The newest document that was read, or the newest one if none was. */
export const latestReading = (items) => items?.find((d) => d.status === "completed") ?? items?.[0];
export const differences = (items) => (latestReading(items)?.rows ?? []).filter((r) => r.result === "differs").map((r) => r.field);

function Row({ row }) {
  const { field, entered, found, result, confidence } = row;
  const differs = result === "differs";
  const Icon = result === "match" ? Check : differs ? TriangleAlert : CircleHelp;
  return (
    <tr className={differs ? "bg-amber-50" : ""}>
      <th scope="row" className="px-5 py-2.5 text-left align-top font-medium">{FIELDS[field]}
        <span className={`flex items-center gap-1.5 whitespace-nowrap ${differs ? "font-semibold text-amber-900" : "font-normal text-muted"}`}><Icon size={16} className={`shrink-0 ${result === "match" ? "text-emerald-700" : ""}`} aria-hidden />{{ match: "Same", differs: "Different", not_found: "Check yourself", not_entered: "Not in form" }[result]}</span></th>
      <td className="px-3 py-2.5 align-top [overflow-wrap:anywhere]">{show(field, entered)}</td>
      <td className="px-3 py-2.5 align-top [overflow-wrap:anywhere]">{found == null ? <span className="text-muted">Not found</span> : show(field, found)}
        {confidence != null && confidence < 0.7 && <span className="block text-muted">Hard to read</span>}</td>
    </tr>
  );
}

export function Comparison({ items, canRead, onRead }) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const doc = latestReading(items);
  if (!doc) return null;
  const count = differences(items).length;
  const readNow = async () => {
    setBusy(true);
    try {
      await api.post(`/documents/${doc.document_id}/read`, null, { timeout: 60000 });
    } catch (e) {
      toast(readError(e).message, "error");
    } finally {
      setBusy(false);
      onRead();
    }
  };
  return (
    <Card className="mt-6 overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
        <div className="min-w-0"><h2 className="text-lg font-semibold">Form and document compared</h2>
          <p className="break-words text-sm text-muted">{doc.document_name}</p></div>
        {canRead && doc.status !== "completed" && <Button kind="secondary" busy={busy} onClick={readNow}>{busy ? "Reading" : doc.status === "pending" ? "Read document" : "Try again"}</Button>}
      </div>
      {doc.status === "completed" ? (
        <>
          <div className="px-5 pb-4"><Alert tone={count ? "warning" : "info"}>
            {count ? `${count} ${count === 1 ? "detail differs" : "details differ"} from the document.` : doc.rows.some((r) => r.result === "match") ? "No differences found in the details that could be read." : "No receipt details could be found in this document."} Automatic reading can be wrong, so check the document yourself.
          </Alert></div>
          <div className="overflow-x-auto border-t border-line">
            <table className="w-full text-sm">
              <thead className="border-b border-line bg-paper text-left text-muted"><tr>{["Detail", "In the form", "In the document"].map((h, i) => <th key={h} scope="col" className={`whitespace-nowrap py-2.5 font-medium ${i ? "px-3" : "px-5"}`}>{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-line">{doc.rows.map((r) => <Row key={r.field} row={r} />)}</tbody>
            </table>
          </div>
        </>
      ) : <p className="border-t border-line px-5 py-4 text-sm text-muted">{PROBLEM[doc.status] ?? "This document has not been read yet."}</p>}
    </Card>
  );
}
