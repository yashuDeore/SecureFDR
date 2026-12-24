import { useState } from "react";

import { CheckBadge, RESULTS } from "../components/Review.jsx";
import { Alert, Button, DataTable, Modal, PageHeader, Select, TextArea } from "../components/ui.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { useForm } from "../hooks/useForm.js";
import { api } from "../services/api.js";
import { date, dateTime, money } from "../utils/format.js";

function Answer({ task, onClose, onDone }) {
  const form = useForm({ result: "", note: "" }, async (v) => {
    await api.post(`/bank-checks/${task.id}/answer`, v);
    onDone();
  });
  const rows = [["Depositor", task.institution_name], ["Bank", task.bank_name], ["Branch", task.branch], ["Receipt number", task.reference_number], ["Amount", money(task.amount)],
    ["Issue date", date(task.issue_date)], ["Maturity date", date(task.maturity_date)], ["Interest rate", task.interest_rate == null ? "Not given" : `${Number(task.interest_rate)}%`]];
  return (
    <Modal title={`Answer for ${task.fdr_code}`} onClose={onClose}>
      <form onSubmit={form.onSubmit} className="space-y-4">
        <Alert>{form.error?.message}</Alert>
        <dl className="grid grid-cols-2 gap-3 text-sm">{rows.map(([k, v]) => <div key={k}><dt className="text-muted">{k}</dt><dd className="break-words font-medium">{v}</dd></div>)}</dl>
        <fieldset className="space-y-2 text-sm">
          <legend className="mb-2 font-medium">What do the bank's records show?</legend>
          {Object.entries(RESULTS).map(([key, text]) => (
            <label key={key} className="flex items-center gap-2"><input type="radio" name="result" value={key} required className="size-4 accent-brand" checked={form.values.result === key} onChange={() => form.set("result", key)} />{text}</label>
          ))}
        </fieldset>
        <TextArea label="Note" optional {...form.bind("note")} />
        <div className="flex justify-end gap-2"><Button kind="secondary" onClick={onClose}>Cancel</Button><Button type="submit" busy={form.busy}>Send answer</Button></div>
      </form>
    </Modal>
  );
}

export default function BankChecks() {
  const { filters, page, set } = useFilters(["status"]);
  const status = filters.status || "pending";
  const query = useApi("/bank-checks", { status, page });
  const toast = useToast();
  const [task, setTask] = useState(null);
  const columns = [
    { head: "Receipt", cell: (t) => <span className="whitespace-nowrap font-semibold">{t.fdr_code}</span> },
    { head: "Depositor", cell: (t) => t.institution_name },
    { head: "Bank", cell: (t) => <>{t.bank_name}<span className="block text-muted">{t.reference_number}</span></> },
    { head: "Amount", right: true, cell: (t) => money(t.amount) },
    { head: "Requested", cell: (t) => dateTime(t.created_at) },
    { head: "Answer", cell: (t) => (t.status === "pending" ? <Button onClick={() => setTask(t)}>Answer</Button> : <CheckBadge check={t} />) },
  ];
  return (
    <>
      <PageHeader title="Bank checks">
        <Select name="Status" options={[{ value: "pending", label: "Waiting" }, { value: "answered", label: "Answered" }, { value: "cancelled", label: "Cancelled" }]} value={status} onChange={(v) => set("status", v)} />
      </PageHeader>
      <div className="mb-4"><Alert tone="info">This is a simulation. You play the bank, and no real bank is contacted.</Alert></div>
      <DataTable query={query} columns={columns} page={page} onPage={(p) => set("page", String(p))}
        empty={status === "pending" ? "No requests are waiting." : "Nothing here yet."} />
      {task && <Answer task={task} onClose={() => setTask(null)} onDone={() => { setTask(null); toast("Answer sent"); query.reload(); }} />}
    </>
  );
}
