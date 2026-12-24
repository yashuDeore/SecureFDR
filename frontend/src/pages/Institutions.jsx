import { Plus } from "lucide-react";
import { useState } from "react";

import { Alert, Badge, Button, Card, DataTable, LoadError, Modal, PageHeader, SearchBox, Select, Spinner, TextField } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useFilters } from "../hooks/useFilters.js";
import { useForm } from "../hooks/useForm.js";
import { P } from "../layouts/nav.js";
import { api } from "../services/api.js";

const CONTACT = ["contact_email", "contact_phone", "address"];
const IDENTITY = ["name", "state", "city"];

function InstitutionForm({ row, manage, onDone, onCancel }) {
  const names = [...(manage ? IDENTITY : []), ...(row ? [] : ["aicte_code"]), ...CONTACT];
  const initial = { ...Object.fromEntries(names.map((n) => [n, row?.[n] ?? ""])), ...(row && manage && { is_active: row.is_active }) };
  const form = useForm(initial, async (values) => {
    const body = { ...values, contact_phone: values.contact_phone || null, address: values.address || null };
    await (row ? api.put(`/institutions/${row.id}`, body) : api.post("/institutions", body));
    onDone();
  });
  return (
    <form onSubmit={form.onSubmit} className="space-y-4">
      <Alert>{form.error?.message}</Alert>
      {manage && <TextField label="Name" maxLength={200} {...form.bind("name")} />}
      {!row && <TextField label="AICTE code" maxLength={32} pattern="[A-Za-z0-9][A-Za-z0-9\-]{2,31}" hint="Letters, digits and hyphens" {...form.bind("aicte_code")} />}
      {manage && <div className="grid gap-4 sm:grid-cols-2"><TextField label="City" maxLength={64} {...form.bind("city")} /><TextField label="State" maxLength={64} {...form.bind("state")} /></div>}
      <TextField label="Contact email" type="email" {...form.bind("contact_email")} />
      <TextField label="Contact phone" type="tel" optional {...form.bind("contact_phone")} />
      <TextField label="Address" maxLength={500} optional {...form.bind("address")} />
      {row && manage && (
        <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-0.5 size-4" checked={form.values.is_active} onChange={(e) => form.set("is_active", e.target.checked)} />
          <span><span className="font-medium">Active</span><span className="block text-muted">Users of an inactive institution cannot sign in.</span></span></label>
      )}
      <div className="flex justify-end gap-2">
        {onCancel && <Button kind="secondary" onClick={onCancel}>Cancel</Button>}
        <Button type="submit" busy={form.busy}>{row ? "Save changes" : "Add institution"}</Button>
      </div>
    </form>
  );
}

function MyInstitution() {
  const { user } = useAuth();
  const toast = useToast();
  const { data, error, reload } = useApi(`/institutions/${user.institution.id}`);
  if (error) return <Card><LoadError error={error} retry={reload} /></Card>;
  if (!data) return <Spinner />;
  return (
    <>
      <PageHeader title="My institution" />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Card className="p-6">
          <h2 className="mb-4 text-lg font-semibold">Registered details</h2>
          <dl className="space-y-3 text-sm">
            {[["Name", data.name], ["AICTE code", data.aicte_code], ["City", data.city], ["State", data.state]].map(([k, v]) => <div key={k}><dt className="text-muted">{k}</dt><dd className="font-medium">{v}</dd></div>)}
          </dl>
          <p className="mt-5 text-sm text-muted">Only AICTE administrators can change these.</p>
        </Card>
        <Card className="p-6"><h2 className="mb-4 text-lg font-semibold">Contact details</h2>
          <InstitutionForm key={data.updated_at} row={data} onDone={() => { toast("Contact details saved"); reload(); }} /></Card>
      </div>
    </>
  );
}

function AllInstitutions() {
  const { can } = useAuth();
  const toast = useToast();
  const manage = can(P.instManage);
  const { filters, page, set } = useFilters(["search", "is_active"]);
  const query = useApi("/institutions", { ...filters, page });
  const [editing, setEditing] = useState(null);
  const columns = [
    { head: "Name", cell: (i) => <span className="font-semibold">{i.name}</span> },
    { head: "AICTE code", cell: (i) => i.aicte_code },
    { head: "Location", cell: (i) => `${i.city}, ${i.state}` },
    { head: "Contact", cell: (i) => <>{i.contact_email}<span className="block text-muted">{i.contact_phone}</span></> },
    { head: "Status", cell: (i) => <Badge value={i.is_active ? "active" : "inactive"} /> },
    manage && { head: "Actions", right: true, cell: (i) => <button type="button" className="font-semibold text-brand hover:underline" aria-label={`Edit ${i.name}`} onClick={() => setEditing(i)}>Edit</button> },
  ].filter(Boolean);
  return (
    <>
      <PageHeader title="Institutions">{manage && <Button onClick={() => setEditing("new")}><Plus size={16} aria-hidden />Add institution</Button>}</PageHeader>
      <div className="mb-4 flex flex-wrap gap-3">
        <SearchBox value={filters.search} onChange={(v) => set("search", v)} placeholder="Search name or AICTE code" />
        <Select name="Status" all="Any status" options={[{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }]} value={filters.is_active} onChange={(v) => set("is_active", v)} />
      </div>
      <DataTable query={query} columns={columns} page={page} onPage={(p) => set("page", String(p))} empty="No institutions match." />
      {editing && (
        <Modal title={editing === "new" ? "Add institution" : "Edit institution"} onClose={() => setEditing(null)}>
          <InstitutionForm manage row={editing === "new" ? null : editing} onCancel={() => setEditing(null)}
            onDone={() => { toast(editing === "new" ? "Institution added" : "Changes saved"); setEditing(null); query.reload(); }} />
        </Modal>
      )}
    </>
  );
}

export default function Institutions() {
  const { can } = useAuth();
  return can(P.instAll) ? <AllInstitutions /> : <MyInstitution />;
}
