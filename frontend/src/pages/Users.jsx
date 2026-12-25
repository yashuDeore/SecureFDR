import { Plus } from "lucide-react";
import { useState } from "react";

import { Alert, Badge, Button, DataTable, Field, Modal, PageHeader, SearchBox, Select, TextField } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { useForm } from "../hooks/useForm.js";
import { api, readError } from "../services/api.js";
import { dateTime, ROLES } from "../utils/format.js";

const roleOptions = Object.entries(ROLES).map(([value, label]) => ({ value, label }));
const isLocked = (u) => u.locked_until && new Date(u.locked_until) > new Date();

function RoleFields({ form }) {
  const institutions = useApi("/institutions", { page_size: 100, is_active: true });
  return (
    <>
      <Field label="Role" error={form.error?.fields.role}>
        {(a) => <select className="input" {...a} value={form.values.role} onChange={(e) => form.set("role", e.target.value)}>{roleOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>}
      </Field>
      {form.values.role === "institution_admin" && (
        <Field label="Institution" error={form.error?.fields.institution_id}>
          {(a) => <select className="input" required {...a} value={form.values.institution_id} onChange={(e) => form.set("institution_id", e.target.value)}>
            <option value="">Choose an institution</option>{institutions.data?.items.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}</select>}
        </Field>
      )}
    </>
  );
}
const roleBody = (v) => ({ role: v.role, institution_id: v.role === "institution_admin" ? v.institution_id : null });

const Buttons = ({ form, onCancel, children }) => (
  <div className="flex justify-end gap-2"><Button kind="secondary" onClick={onCancel}>Cancel</Button><Button type="submit" busy={form.busy}>{children}</Button></div>
);

function CreateForm({ onDone, onCancel }) {
  const form = useForm({ full_name: "", email: "", role: "institution_admin", institution_id: "" }, async (v) =>
    onDone((await api.post("/users", { full_name: v.full_name, email: v.email, ...roleBody(v) })).data));
  return (
    <form onSubmit={form.onSubmit} className="space-y-4">
      <Alert>{form.error?.message}</Alert>
      <TextField label="Full name" maxLength={120} {...form.bind("full_name")} />
      <TextField label="Email" type="email" autoComplete="off" {...form.bind("email")} />
      <RoleFields form={form} />
      <Buttons form={form} onCancel={onCancel}>Create user</Buttons>
    </form>
  );
}

function RoleForm({ user, onDone, onCancel }) {
  const form = useForm({ role: user.role, institution_id: user.institution?.id ?? "" }, async (v) => {
    await api.put(`/users/${user.id}/role`, roleBody(v));
    onDone();
  });
  return (
    <form onSubmit={form.onSubmit} className="space-y-4">
      <Alert>{form.error?.message}</Alert>
      <p className="text-sm">{user.full_name} will be signed out and get the new role at once.</p>
      <RoleFields form={form} />
      <Buttons form={form} onCancel={onCancel}>Change role</Buttons>
    </form>
  );
}

function NameForm({ user, onDone, onCancel }) {
  const form = useForm({ full_name: user.full_name }, async (v) => { await api.patch(`/users/${user.id}`, v); onDone(); });
  return <form onSubmit={form.onSubmit} className="space-y-4"><Alert>{form.error?.message}</Alert><TextField label="Full name" maxLength={120} {...form.bind("full_name")} /><Buttons form={form} onCancel={onCancel}>Save name</Buttons></form>;
}

function Manage({ user, self, onClose, onChanged, onPassword }) {
  const [view, setView] = useState("menu");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const act = async (call, message) => {
    setBusy(true);
    setError("");
    try {
      const { data } = await call();
      if (data?.temporary_password) onPassword(data);
      else onChanged(message);
    } catch (e) {
      setError(readError(e).message);
      setBusy(false);
    }
  };
  if (view === "role") return <Modal title="Change role" onClose={onClose}><RoleForm user={user} onCancel={() => setView("menu")} onDone={() => onChanged("Role changed")} /></Modal>;
  if (view === "name") return <Modal title="Change name" onClose={onClose}><NameForm user={user} onCancel={() => setView("menu")} onDone={() => onChanged("Name saved")} /></Modal>;
  return (
    <Modal title={user.full_name} onClose={onClose}>
      <div className="space-y-4">
        <Alert>{error}</Alert>
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          {[["Email", user.email], ["Role", ROLES[user.role]], ["Institution", user.institution?.name ?? "None"], ["Last sign-in", dateTime(user.last_login_at)], ["Created", dateTime(user.created_at)],
            ["Locked until", isLocked(user) ? dateTime(user.locked_until) : "Not locked"], ["Two-step sign-in", user.mfa_enabled ? "On" : "Off"]].map(([k, v]) => <div key={k}><dt className="text-muted">{k}</dt><dd className="break-words font-medium">{v}</dd></div>)}
        </dl>
        {self && <Alert tone="info">This is your account. Another super administrator must change your role, status or password here.</Alert>}
        <div className="flex flex-wrap gap-2 border-t border-line pt-4">
          <Button kind="secondary" onClick={() => setView("name")}>Change name</Button>
          {!self && <Button kind="secondary" onClick={() => setView("role")}>Change role</Button>}
          {isLocked(user) && <Button kind="secondary" busy={busy} onClick={() => act(() => api.post(`/users/${user.id}/unlock`), "Account unlocked")}>Unlock</Button>}
          {!self && <Button kind="secondary" onClick={() => setView("reset")} disabled={view === "reset"}>Reset password</Button>}
          {!self && user.mfa_enabled && <Button kind="secondary" onClick={() => setView("mfa")} disabled={view === "mfa"}>Turn off two-step sign-in</Button>}
          {!self && (user.is_active ? <Button kind="danger" busy={busy} onClick={() => act(() => api.patch(`/users/${user.id}`, { is_active: false }), "User deactivated")}>Deactivate</Button>
            : <Button busy={busy} onClick={() => act(() => api.patch(`/users/${user.id}`, { is_active: true }), "User activated")}>Activate</Button>)}
        </div>
        {view === "reset" && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-paper p-3 text-sm"><span>The current password stops working at once.</span>
            <Button kind="danger" busy={busy} onClick={() => act(() => api.post(`/users/${user.id}/reset-password`))}>Reset now</Button></div>
        )}
        {view === "mfa" && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-paper p-3 text-sm"><span>Only for a lost phone. First make sure that the request really comes from {user.full_name}.</span>
            <Button kind="danger" busy={busy} onClick={() => act(() => api.post(`/users/${user.id}/mfa-off`), "Two-step sign-in turned off")}>Turn off now</Button></div>
        )}
      </div>
    </Modal>
  );
}

export default function UsersPage() {
  const { user: me } = useAuth();
  const toast = useToast();
  const { filters, page, set } = useFilters(["search", "role"]);
  const query = useApi("/users", { ...filters, page });
  const [open, setOpen] = useState(null);
  const [issued, setIssued] = useState(null);
  const finish = (message) => { if (message) toast(message); setOpen(null); query.reload(); };
  const showPassword = (data) => { setIssued(data); finish(); };
  const columns = [
    { head: "Name", cell: (u) => <><span className="font-semibold">{u.full_name}</span><span className="block text-muted">{u.email}</span></> },
    { head: "Role", cell: (u) => <>{ROLES[u.role]}<span className="block text-muted">{u.institution?.name}</span></> },
    { head: "Last sign-in", cell: (u) => <span className="whitespace-nowrap">{dateTime(u.last_login_at)}</span> },
    { head: "Status", cell: (u) => <Badge value={!u.is_active ? "inactive" : isLocked(u) ? "locked" : "active"} /> },
    { head: "Actions", right: true, cell: (u) => <button type="button" aria-label={`Manage ${u.full_name}`} className="font-semibold text-brand hover:underline" onClick={() => setOpen(u)}>Manage</button> },
  ];
  return (
    <>
      <PageHeader title="Users"><Button onClick={() => setOpen("new")}><Plus size={16} aria-hidden />Create user</Button></PageHeader>
      <div className="mb-4 flex flex-wrap gap-3">
        <SearchBox value={filters.search} onChange={(v) => set("search", v)} placeholder="Search name or email" />
        <Select name="Role" all="Any role" options={roleOptions} value={filters.role} onChange={(v) => set("role", v)} />
      </div>
      <DataTable query={query} columns={columns} page={page} onPage={(p) => set("page", String(p))} empty="No users match." />
      {open === "new" && <Modal title="Create user" onClose={() => setOpen(null)}><CreateForm onDone={showPassword} onCancel={() => setOpen(null)} /></Modal>}
      {open && open !== "new" && <Manage user={open} self={open.id === me.id} onClose={() => setOpen(null)} onChanged={finish} onPassword={showPassword} />}
      {issued && (
        <Modal title="Temporary password" onClose={() => setIssued(null)}>
          <p className="text-sm">Give this to {issued.user.full_name} privately. It is shown only once, and they must replace it when they sign in.</p>
          <p className="my-4 select-all break-all rounded-md bg-paper p-3 text-center font-mono text-lg">{issued.temporary_password}</p>
          <div className="flex justify-end"><Button onClick={() => setIssued(null)}>I have saved it</Button></div>
        </Modal>
      )}
    </>
  );
}
