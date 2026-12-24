import { useState } from "react";
import { Link } from "react-router";

import { useAuth } from "../context/AuthContext.jsx";
import { useForm } from "../hooks/useForm.js";
import { P } from "../layouts/nav.js";
import { api } from "../services/api.js";
import { date, dateTime, money } from "../utils/format.js";
import { Alert, Badge, Button, Card, Modal, TextArea, TextField } from "./ui.jsx";

const TYPES = { release: "Release of the deposit", refund: "Refund to the institution" };
export const KINDS = {
  renewals: { one: "Renewal", decide: P.renewalDecide },
  releases: { one: "Release", decide: P.releaseDecide },
};
export const RequestBadge = ({ status }) => <Badge value={status}>{{ pending: "Waiting for a decision", approved: "Approved", rejected: "Refused" }[status]}</Badge>;

/** What was asked for, in one or two lines. */
export const Asked = ({ kind, item: r }) => (kind === "renewals" ? (
  <>{money(r.new_amount)} until {date(r.new_maturity_date)}<span className="block text-muted">New receipt {r.new_reference_number}, from {date(r.new_issue_date)}{r.new_interest_rate != null && `, ${Number(r.new_interest_rate)}%`}</span></>
) : <>{TYPES[r.request_type]}<span className="block whitespace-pre-line text-muted [overflow-wrap:anywhere]">{r.reason}</span></>);

const Buttons = ({ form, onClose, children }) => (
  <div className="flex justify-end gap-2"><Button kind="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={form.busy}>{children}</Button></div>
);

export function RenewalForm({ fdr, onClose, onDone }) {
  const form = useForm({ new_reference_number: "", new_amount: fdr.amount, new_issue_date: fdr.maturity_date, new_maturity_date: "", new_interest_rate: "" }, async (v) => {
    await api.post(`/fdr/${fdr.id}/renewal`, { ...v, new_interest_rate: v.new_interest_rate || null });
    onDone("Renewal requested");
  });
  return (
    <Modal title={`Renew ${fdr.fdr_code}`} onClose={onClose}>
      <form onSubmit={form.onSubmit} className="space-y-4">
        <Alert>{form.error?.message}</Alert>
        <p className="text-sm">Enter the details of the new deposit. If an officer approves, you get a new draft to upload the new receipt to.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="New receipt number" maxLength={64} {...form.bind("new_reference_number")} />
          <TextField label="New amount (₹)" type="number" min="0.01" step="0.01" inputMode="decimal" {...form.bind("new_amount")} />
          <TextField label="New issue date" type="date" min={fdr.maturity_date} {...form.bind("new_issue_date")} />
          <TextField label="New maturity date" type="date" min={form.values.new_issue_date || undefined} {...form.bind("new_maturity_date")} />
          <TextField label="New interest rate (%)" type="number" min="0" max="100" step="0.01" optional {...form.bind("new_interest_rate")} />
        </div>
        <Buttons form={form} onClose={onClose}>Request renewal</Buttons>
      </form>
    </Modal>
  );
}

const Choice = ({ form, name, options, legend }) => (
  <fieldset className="space-y-2 text-sm">
    <legend className="mb-2 font-medium">{legend}</legend>
    {Object.entries(options).map(([key, text]) => (
      <label key={key} className="flex items-center gap-2"><input type="radio" name={name} value={key} required className="size-4 accent-brand" checked={form.values[name] === key} onChange={() => form.set(name, key)} />{text}</label>
    ))}
  </fieldset>
);

export function ReleaseForm({ fdr, onClose, onDone }) {
  const form = useForm({ request_type: "", reason: "" }, async (v) => {
    await api.post(`/fdr/${fdr.id}/release-request`, v);
    onDone("Request sent");
  });
  return (
    <Modal title={`Release ${fdr.fdr_code}`} onClose={onClose}>
      <form onSubmit={form.onSubmit} className="space-y-4">
        <Alert>{form.error?.message}</Alert>
        <Choice form={form} name="request_type" options={TYPES} legend="What do you need?" />
        <TextArea label="Reason" hint="The officer reads this. At least 10 characters." minLength={10} {...form.bind("reason")} />
        <Buttons form={form} onClose={onClose}>Send request</Buttons>
      </form>
    </Modal>
  );
}

export function DecideForm({ kind, item, onClose, onDone }) {
  const form = useForm({ decision: "", note: "" }, async (v) => {
    await api.post(`/${kind}/${item.id}/decision`, v);
    onDone(v.decision === "approved" ? "Request approved" : "Request refused");
  });
  const refused = form.values.decision === "rejected";
  const f = item.fdr;
  return (
    <Modal title={`${KINDS[kind].one} of ${f.fdr_code}`} onClose={onClose}>
      <form onSubmit={form.onSubmit} className="space-y-4">
        <Alert>{form.error?.message}</Alert>
        <dl className="space-y-3 text-sm">
          <div><dt className="text-muted">Deposit now</dt><dd className="font-medium">{money(f.amount)} at {f.bank_name}, matures {date(f.maturity_date)}</dd><dd className="text-muted">{f.institution.name}</dd></div>
          <div><dt className="text-muted">Asked for</dt><dd className="font-medium"><Asked kind={kind} item={item} /></dd></div>
        </dl>
        <Choice form={form} name="decision" options={{ approved: "Approve", rejected: "Refuse" }} legend="Your decision" />
        <TextArea label={refused ? "Reason" : "Note"} optional={!refused} minLength={refused ? 10 : undefined} hint={`The institution can read this.${refused ? " At least 10 characters." : ""}`} {...form.bind("note")} />
        <p className="text-sm text-muted">{kind === "renewals" ? "Approving ends this deposit and creates a draft for the new receipt, which is verified separately." : "Approving ends this deposit here. SecureFDR does not move any money."} You can't undo your decision.</p>
        <Buttons form={form} onClose={onClose}>Save decision</Buttons>
      </form>
    </Modal>
  );
}

/** Requests on one deposit. */
export function RequestsCard({ fdr, renewals, releases, onDone }) {
  const { can } = useAuth();
  const [open, setOpen] = useState(null);
  const items = [...renewals.map((item) => ({ kind: "renewals", item })), ...releases.map((item) => ({ kind: "releases", item }))]
    .sort((a, b) => b.item.created_at.localeCompare(a.item.created_at));
  if (!items.length) return null;
  return (
    <Card className="mt-6">
      <h2 className="px-5 py-4 text-lg font-semibold">Renewal and release requests</h2>
      <ul className="divide-y divide-line border-t border-line">
        {items.map(({ kind, item: r }) => (
          <li key={r.id} className="space-y-2 px-5 py-4 text-sm">
            <p className="flex flex-wrap items-center gap-2 font-medium">{KINDS[kind].one}<RequestBadge status={r.status} /></p>
            {r.new_fdr_id === fdr.id ? <p>This deposit renews <Link className="font-semibold text-brand underline" to={`/fdr/${r.fdr.id}`}>{r.fdr.fdr_code}</Link>.</p> : (
              <>
                <div><Asked kind={kind} item={r} /></div>
                {r.new_fdr_id && can(P.fdrCreate) && <Link className="inline-block font-semibold text-brand underline" to={`/fdr/${r.new_fdr_id}`}>Open the new deposit</Link>}
              </>
            )}
            {r.decision_note && <p className="whitespace-pre-line [overflow-wrap:anywhere]">Officer: {r.decision_note}</p>}
            <p className="text-muted">{r.decided_at ? `Decided ${dateTime(r.decided_at)}` : `Requested ${dateTime(r.created_at)}`}</p>
            {r.status === "pending" && can(KINDS[kind].decide) && <Button onClick={() => setOpen({ kind, item: r })}>Decide</Button>}
          </li>
        ))}
      </ul>
      {open && <DecideForm {...open} onClose={() => setOpen(null)} onDone={(m) => { setOpen(null); onDone(m); }} />}
    </Card>
  );
}
