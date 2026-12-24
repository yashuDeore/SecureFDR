import { useNavigate, useParams } from "react-router";

import { Alert, Button, Card, LoadError, PageHeader, Spinner, TextField } from "../components/ui.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useForm } from "../hooks/useForm.js";
import { api } from "../services/api.js";

const FIELDS = ["bank_name", "branch", "reference_number", "amount", "issue_date", "maturity_date", "interest_rate"];

function Form({ fdr }) {
  const navigate = useNavigate();
  const toast = useToast();
  const form = useForm(Object.fromEntries(FIELDS.map((f) => [f, fdr?.[f] ?? ""])), async (values) => {
    const body = { ...values, interest_rate: values.interest_rate || null };
    const { data } = fdr ? await api.put(`/fdr/${fdr.id}`, body) : await api.post("/fdr", body);
    toast(fdr ? "Changes saved" : "Draft saved. Now upload the receipt.");
    navigate(`/fdr/${data.id}`, { replace: true });
  });
  return (
    <>
      <PageHeader title={fdr ? `Edit ${fdr.fdr_code}` : "Add FDR"} />
      <Card className="max-w-3xl p-6">
        <form onSubmit={form.onSubmit} className="space-y-5">
          <Alert>{form.error?.message}</Alert>
          <div className="grid gap-5 sm:grid-cols-2">
            <TextField label="Bank name" maxLength={120} {...form.bind("bank_name")} />
            <TextField label="Branch" maxLength={120} {...form.bind("branch")} />
            <TextField label="Receipt number" maxLength={64} hint="As printed on the receipt" {...form.bind("reference_number")} />
            <TextField label="Deposit amount (₹)" type="number" min="0.01" step="0.01" inputMode="decimal" {...form.bind("amount")} />
            <TextField label="Issue date" type="date" {...form.bind("issue_date")} />
            <TextField label="Maturity date" type="date" min={form.values.issue_date || undefined} {...form.bind("maturity_date")} />
            <TextField label="Interest rate (% a year)" type="number" min="0" max="100" step="0.01" optional {...form.bind("interest_rate")} />
          </div>
          <div className="flex gap-2 border-t border-line pt-5">
            <Button type="submit" busy={form.busy}>{fdr ? "Save changes" : "Save draft"}</Button>
            <Button kind="secondary" onClick={() => navigate(-1)}>Cancel</Button>
          </div>
        </form>
      </Card>
    </>
  );
}

function Edit({ id }) {
  const { data, error, reload } = useApi(`/fdr/${id}`);
  if (error) return <Card><LoadError error={error} retry={reload} /></Card>;
  return data ? <Form fdr={data} /> : <Spinner />;
}

export default function FdrForm() {
  const { id } = useParams();
  return id ? <Edit id={id} /> : <Form />;
}
