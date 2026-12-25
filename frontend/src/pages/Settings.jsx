import { Alert, Badge, Button, Card, LoadError, PageHeader, Spinner, TextField } from "../components/ui.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useForm } from "../hooks/useForm.js";
import { api } from "../services/api.js";

const FIELDS = [
  ["login_max_failures", "Wrong passwords before an account locks", 3, 10],
  ["login_lock_minutes", "Minutes an account stays locked", 5, 1440],
  ["session_hours", "Hours before people must sign in again", 1, 24],
  ["review_reminder_days", "Days before officers are reminded about a waiting FDR", 1, 30],
];

function Form({ saved }) {
  const toast = useToast();
  const form = useForm({ ...Object.fromEntries(FIELDS.map(([name]) => [name, String(saved[name])])), require_staff_mfa: saved.require_staff_mfa }, async (values) => {
    await api.put("/settings", { ...values, ...Object.fromEntries(FIELDS.map(([name]) => [name, Number(values[name])])) });
    toast("Settings saved");
  });
  return (
    <form onSubmit={form.onSubmit} className="space-y-5">
      <Alert>{form.error?.message}</Alert>
      {FIELDS.map(([name, text, min, max]) => (
        <TextField key={name} label={text} type="number" min={min} max={max} step="1" hint={`${min} to ${max}`} className="max-w-32" {...form.bind(name)} />
      ))}
      <label className="flex items-start gap-3 border-t border-line pt-5 text-sm">
        <input type="checkbox" name="require_staff_mfa" className="mt-0.5 size-4 accent-brand" checked={form.values.require_staff_mfa} onChange={(e) => form.set("require_staff_mfa", e.target.checked)} />
        <span><span className="font-medium">Require two-step sign-in for staff</span><span className="mt-1 block text-muted">Officers, the bank desk and administrators must set it up before they can continue. Applies at once. Turn it on for your own account first.</span></span>
      </label>
      <Button type="submit" busy={form.busy}>Save settings</Button>
      <p className="text-sm text-muted">The numbers apply from the next sign-in. Every change is written to the audit log.</p>
    </form>
  );
}

const Row = ({ name, on, children }) => (
  <div className="py-3"><dt className="flex items-center justify-between gap-3 font-medium">{name}<Badge value={on ? "active" : "inactive"}>{on ? "On" : "Off"}</Badge></dt><dd className="mt-1 text-muted">{children}</dd></div>
);

export default function Settings() {
  const { data, error, reload } = useApi("/settings");
  return (
    <>
      <PageHeader title="Settings" />
      {error ? <Card><LoadError error={error} retry={reload} /></Card> : !data ? <Spinner /> : (
        <div className="grid items-start gap-6 lg:grid-cols-2">
          <Card className="p-6"><h2 className="mb-4 text-lg font-semibold">Sign-in and reminders</h2><Form saved={data} /></Card>
          <Card className="p-6">
            <h2 className="mb-2 text-lg font-semibold">Services</h2>
            <dl className="divide-y divide-line text-sm">
              <Row name="Email" on={data.email_enabled}>{data.email_enabled ? "Notices and password reset links are sent by email." : "No mail server is set up. Notices still appear in the app. Password reset messages are saved in the outbox folder on a development copy."}</Row>
              <Row name="Reading photos and scans" on={data.scan_reading_enabled}>{data.scan_reading_enabled ? "Tesseract is installed." : "Needs Tesseract. PDFs with real text are read without it."}</Row>
            </dl>
            <p className="mt-3 text-sm text-muted">These are set up in the .env file on the server.</p>
          </Card>
        </div>
      )}
    </>
  );
}
