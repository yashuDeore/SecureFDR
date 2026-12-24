import { BadgeCheck, Ban, Check, Landmark, UserCheck, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useForm } from "../hooks/useForm.js";
import { api, readError } from "../services/api.js";
import { date, dateTime, money } from "../utils/format.js";
import { Alert, Badge, Button, Card, LoadError, Modal, Spinner, TextArea } from "./ui.jsx";

export const FIELDS = {
  bank_name: "Bank name", branch: "Branch", reference_number: "Receipt number", amount: "Deposit amount", issue_date: "Issue date",
  maturity_date: "Maturity date", interest_rate: "Interest rate", institution: "Institution", document: "Unclear or wrong document", other: "Something else",
};
export const RESULTS = { match: "Details match", mismatch: "Details differ", not_found: "No such deposit" };
const TONE = { match: "verified", mismatch: "rejected", not_found: "rejected" };

export const CheckBadge = ({ check }) => {
  if (!check) return <span className="text-muted">Not asked</span>;
  if (check.status === "pending") return <Badge value="pending_verification">Waiting for bank</Badge>;
  return check.result ? <Badge value={TONE[check.result]}>{RESULTS[check.result]}</Badge> : <Badge value="closed">Cancelled</Badge>;
};

function RejectForm({ fdr, differing, onClose, onDone }) {
  const [marked, setMarked] = useState(differing);
  const form = useForm({ observations: "" }, async (v) => {
    await api.post(`/fdr/${fdr.id}/reject`, { ...v, discrepancies: marked });
    onDone("FDR rejected");
  });
  const toggle = (key) => setMarked((m) => (m.includes(key) ? m.filter((k) => k !== key) : [...m, key]));
  return (
    <Modal title={`Reject ${fdr.fdr_code}`} onClose={onClose}>
      <form onSubmit={form.onSubmit} className="space-y-4">
        <Alert>{form.error?.message}</Alert>
        <fieldset>
          <legend className="mb-2 text-sm font-medium">What is wrong?</legend>
          {differing.length > 0 && <p className="mb-2 text-sm text-muted">Differences found in the document are already ticked. Check them first.</p>}
          <div className="grid gap-2 text-sm sm:grid-cols-2">
            {Object.entries(FIELDS).map(([key, text]) => (
              <label key={key} className="flex items-center gap-2"><input type="checkbox" name={key} className="size-4 accent-brand" checked={marked.includes(key)} onChange={() => toggle(key)} />{text}</label>
            ))}
          </div>
          {form.error?.fields.discrepancies && <p className="mt-1 text-sm text-red-700">Choose at least one.</p>}
        </fieldset>
        <TextArea label="Reason" hint="The institution reads this. At least 10 characters." minLength={10} {...form.bind("observations")} />
        <div className="flex justify-end gap-2"><Button kind="secondary" onClick={onClose}>Cancel</Button>
          <Button kind="danger" type="submit" busy={form.busy} disabled={!marked.length}>Reject FDR</Button></div>
      </form>
    </Modal>
  );
}

function ApproveForm({ fdr, differing, onClose, onDone }) {
  const form = useForm({ observations: "" }, async (v) => {
    await api.post(`/fdr/${fdr.id}/verify`, v);
    onDone("FDR approved");
  });
  return (
    <Modal title={`Approve ${fdr.fdr_code}`} onClose={onClose}>
      <form onSubmit={form.onSubmit} className="space-y-4">
        <Alert>{form.error?.message}</Alert>
        <p className="text-sm">You confirm that the uploaded receipt shows <strong>{money(fdr.amount)}</strong> at <strong>{fdr.bank_name}</strong>, receipt <strong>{fdr.reference_number}</strong>, maturing on <strong>{date(fdr.maturity_date)}</strong>. This can't be undone.</p>
        {differing.length > 0 && <Alert tone="warning">The document seems to differ in: {differing.map((k) => FIELDS[k]).join(", ")}. Approve only if you checked this yourself.</Alert>}
        <TextArea label="Note" optional hint="The institution can read this." {...form.bind("observations")} />
        <div className="flex justify-end gap-2"><Button kind="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" busy={form.busy}>Approve FDR</Button></div>
      </form>
    </Modal>
  );
}

/** Shown to officers while an FDR waits for a decision. The API enforces every rule again. */
export function ReviewPanel({ id, differing, onChange }) {
  const { user } = useAuth();
  const toast = useToast();
  const review = useApi(`/fdr/${id}/review`);
  const [open, setOpen] = useState(null);
  const [busy, setBusy] = useState(false);

  if (review.error) return <Card className="mb-6"><LoadError error={review.error} retry={review.reload} /></Card>;
  if (!review.data) return <Card className="mb-6"><Spinner /></Card>;
  // Status and reviewer come from the same reply, so they always agree.
  const { fdr, reviewer, bank_check: check, duplicates } = review.data;
  const started = fdr.verification_status === "under_review";
  const mine = started && reviewer?.id === user.id;
  const refresh = (message) => { if (message) toast(message); setOpen(null); review.reload(); onChange(); };

  async function run(path, message) {
    setBusy(true);
    try {
      await api.post(`/fdr/${id}/${path}`);
      refresh(message);
    } catch (e) {
      toast(readError(e).message, "error");
      refresh();
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="mb-6 p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold">Your review</h2>
          <p className="text-sm text-muted">{!started ? "Start the review to reserve this FDR for yourself." : mine ? "Download the receipt and compare it with the details below." : `${reviewer.full_name} is reviewing this FDR.`}</p>
        </div>
        {!mine ? <Button busy={busy} onClick={() => run("review", "Review started")}><UserCheck size={16} aria-hidden />{started ? "Take over review" : "Start review"}</Button> : (
          <div className="flex gap-2">
            <Button kind="secondary" onClick={() => setOpen("reject")}><Ban size={16} aria-hidden />Reject</Button>
            <Button disabled={check?.result !== "match"} onClick={() => setOpen("approve")}><BadgeCheck size={16} aria-hidden />Approve</Button>
          </div>
        )}
      </div>
      {started && (
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4 text-sm">
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-2 font-medium"><Landmark size={18} className="text-brand" aria-hidden />Bank check (simulated) <CheckBadge check={check} /></p>
            {check?.note && <p className="mt-1 whitespace-pre-line break-words">{check.note}</p>}
            {mine && check?.result !== "match" && <p className="mt-1 text-muted">You can approve once the bank confirms that the details match. You can reject at any time.</p>}
          </div>
          {mine && check?.status !== "pending" && check?.result !== "match" && <Button kind="secondary" busy={busy} onClick={() => run("bank-check", "Bank check requested")}>{check ? "Ask the bank again" : "Ask the bank"}</Button>}
          {mine && check?.status === "pending" && <Button kind="secondary" onClick={review.reload}>Check for a reply</Button>}
        </div>
      )}
      {duplicates.length > 0 && (
        <div className="mt-4"><Alert tone="warning">
          <p className="font-medium">Possible duplicate</p>
          <ul>{duplicates.map((d) => (
            <li key={d.id}><Link to={`/fdr/${d.id}`} className="font-semibold underline">{d.fdr_code}</Link> from {d.institution_name} has the same {d.same.map((s) => (s === "document" ? "file" : "receipt number")).join(" and ")}.</li>
          ))}</ul>
        </Alert></div>
      )}
      {open === "reject" && <RejectForm fdr={fdr} differing={differing} onClose={() => setOpen(null)} onDone={refresh} />}
      {open === "approve" && <ApproveForm fdr={fdr} differing={differing} onClose={() => setOpen(null)} onDone={refresh} />}
    </Card>
  );
}

export const Decisions = ({ items }) => (
  <Card className="mt-6">
    <h2 className="px-5 py-4 text-lg font-semibold">Decisions</h2>
    <ul className="divide-y divide-line border-t border-line">
      {items.map((d) => (
        <li key={d.id} className="px-5 py-4 text-sm">
          <p className="flex flex-wrap items-center gap-x-2 font-medium">
            {d.decision === "verified" ? <Check size={16} className="text-emerald-700" aria-hidden /> : <X size={16} className="text-red-700" aria-hidden />}
            {d.decision === "verified" ? "Approved" : "Rejected"}<span className="font-normal text-muted">{dateTime(d.created_at)}</span>
          </p>
          {d.discrepancies?.length > 0 && <p className="mt-1">Wrong: {d.discrepancies.map((k) => FIELDS[k] ?? k).join(", ")}</p>}
          {d.observations && <p className="mt-1 whitespace-pre-line break-words">{d.observations}</p>}
        </li>
      ))}
    </ul>
  </Card>
);
