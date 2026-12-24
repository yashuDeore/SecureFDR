import { ArrowLeft, Check, Download, FileText, HandCoins, Pencil, RefreshCw, Send, Trash2, Upload, X } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useParams } from "react-router";

import { Comparison, differences } from "../components/Comparison.jsx";
import { Decisions, FIELDS, ReviewPanel } from "../components/Review.jsx";
import { ReleaseForm, RenewalForm, RequestsCard } from "../components/Requests.jsx";
import { Alert, Badge, Button, buttonClass, Card, LoadError, Modal, PageHeader, Spinner } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { P } from "../layouts/nav.js";
import { api, downloadDocument, readError } from "../services/api.js";
import { date, dateTime, ended, fileSize, money, timeLeft } from "../utils/format.js";

const STEPS = [["draft", "Draft"], ["pending_verification", "Awaiting verification"], ["under_review", "Under review"], ["verified", "Verified"]];

function Progress({ status }) {
  const rejected = status === "rejected";
  const at = rejected ? 3 : Math.max(0, STEPS.findIndex(([s]) => s === (status === "submitted" ? "pending_verification" : status)));
  return (
    <ol className="mb-6 grid gap-2 sm:grid-cols-4">
      {STEPS.map(([key, text], i) => {
        const done = i < at || status === "verified";
        const failed = rejected && i === 3;
        return (
          <li key={key} aria-current={i === at ? "step" : undefined}
            className={`flex items-center gap-1.5 border-t-4 pt-2 text-sm ${failed ? "border-red-700 font-semibold text-red-800" : i <= at ? "border-brand" : "border-line text-muted"} ${i === at ? "font-semibold" : ""}`}>
            {failed ? <X size={16} aria-hidden /> : done && <Check size={16} className="text-brand" aria-hidden />}{failed ? "Rejected" : text}
          </li>
        );
      })}
    </ol>
  );
}

const MAX = 10 * 1024 * 1024;

function Uploader({ fdrId, onDone }) {
  const input = useRef(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const [error, setError] = useState("");
  const toast = useToast();

  async function send(file) {
    if (!file || busy) return;
    setError("");
    if (file.size > MAX) { setError("Files may be at most 10 MB."); return; }
    setBusy(true);
    try {
      const body = new FormData();
      body.append("file", file);
      const { data: doc } = await api.post(`/fdr/${fdrId}/documents`, body, { timeout: 120000 });
      toast("Document uploaded");
      onDone();
      // Reading is a convenience: if it fails, the page offers to try again.
      await api.post(`/documents/${doc.id}/read`, null, { timeout: 60000 }).catch(() => {});
      onDone();
    } catch (e) {
      setError(readError(e).message);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  return (
    <div className="space-y-3 border-t border-line p-5">
      <Alert>{error}</Alert>
      <div onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); send(e.dataTransfer.files[0]); }}
        className={`flex flex-col items-center gap-2 rounded-md border-2 border-dashed p-6 text-center text-sm ${over ? "border-brand bg-blue-50" : "border-line"}`}>
        <Button kind="secondary" busy={busy} onClick={() => input.current.click()}>{!busy && <Upload size={16} aria-hidden />}{busy ? "Uploading and reading" : "Choose a file"}</Button>
        <p className="text-muted">or drop it here. PDF, PNG or JPEG, up to 10 MB.</p>
        <input ref={input} type="file" aria-label="Receipt document" accept=".pdf,.png,.jpg,.jpeg" className="sr-only" tabIndex={-1} onChange={(e) => send(e.target.files[0])} />
      </div>
    </div>
  );
}

export default function FdrDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const toast = useToast();
  const fdr = useApi(`/fdr/${id}`);
  const docs = useApi(`/fdr/${id}/documents`);
  const decisions = useApi(`/fdr/${id}/decisions`);
  const renewals = useApi("/renewals", { fdr_id: id });
  const releases = useApi("/releases", { fdr_id: id });
  const compared = useApi(`/fdr/${id}/comparison`);
  const [confirm, setConfirm] = useState(null);
  const [busy, setBusy] = useState(false);

  if (fdr.error) return <Card>{fdr.status === 404 ? <LoadError error={{ message: "This receipt does not exist, or you do not have access to it." }} /> : <LoadError error={fdr.error} retry={fdr.reload} />}</Card>;
  if (!fdr.data) return <Spinner />;
  const f = fdr.data;
  const owner = can(P.fdrCreate);
  const editable = owner && ["draft", "rejected"].includes(f.verification_status);
  const hasDocs = docs.data?.length > 0;
  const rejection = owner && f.verification_status === "rejected" && decisions.data?.[0];
  const waiting = ["pending_verification", "under_review"].includes(f.verification_status);

  const live = owner && ["active", "expiring_soon", "matured"].includes(f.admin_status);
  const requestDone = (message) => { toast(message); setConfirm(null); fdr.reload(); renewals.reload(); releases.reload(); };
  const refreshDocs = () => { docs.reload(); compared.reload(); };

  async function run(action, message) {
    setBusy(true);
    try {
      await action();
      if (message) toast(message);
      fdr.reload();
      refreshDocs();
    } catch (e) {
      toast(readError(e).message, "error");
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  }

  const rows = [
    ["Institution", f.institution.name], ["Bank", f.bank_name], ["Branch", f.branch], ["Receipt number", f.reference_number],
    ["Issue date", date(f.issue_date)], ["Maturity date", date(f.maturity_date)],
    ["Interest rate", f.interest_rate == null ? "Not given" : `${Number(f.interest_rate)}% a year`],
    ["Submitted", f.submitted_at ? dateTime(f.submitted_at) : "Not submitted"], ["Last updated", dateTime(f.updated_at)],
  ];
  return (
    <>
      <PageHeader title={f.fdr_code} back={<Link to="/fdr" className="mb-1 inline-flex items-center gap-1 text-sm font-semibold text-brand"><ArrowLeft size={16} aria-hidden />Fixed deposits</Link>}>
        {editable && <Link to={`/fdr/${id}/edit`} className={buttonClass("secondary")}><Pencil size={16} aria-hidden />Edit</Link>}
        {editable && <Button disabled={!hasDocs} onClick={() => setConfirm({ kind: "submit" })}><Send size={16} aria-hidden />Submit for verification</Button>}
        {live && <Button kind="secondary" onClick={() => setConfirm({ kind: "release" })}><HandCoins size={16} aria-hidden />Request release</Button>}
        {live && <Button onClick={() => setConfirm({ kind: "renew" })}><RefreshCw size={16} aria-hidden />Renew</Button>}
      </PageHeader>
      <Progress status={f.verification_status} />
      {rejection && (
        <div className="mb-6"><Alert>
          <p className="font-medium">Rejected. Correct the details, then submit again.</p>
          <p>Wrong: {rejection.discrepancies.map((k) => FIELDS[k] ?? k).join(", ")}</p>
          <p className="whitespace-pre-line break-words">{rejection.observations}</p>
        </Alert></div>
      )}
      {can(P.verify) && waiting && <ReviewPanel id={id} differing={differences(compared.data)} onChange={() => { fdr.reload(); decisions.reload(); }} />}
      {editable && docs.data && !hasDocs && <div className="mb-6"><Alert tone="info">Upload the receipt below, then submit it for verification.</Alert></div>}
      <div className="grid items-start gap-6 lg:grid-cols-5">
        <div className="min-w-0 lg:col-span-3"><Card className="p-6">
          <div className="mb-5 flex flex-wrap items-end justify-between gap-3 border-b border-line pb-5">
            <div><p className="text-sm text-muted">Deposit amount</p><p className="text-3xl font-semibold tabular-nums">{money(f.amount)}</p></div>
            <div className="text-right text-sm"><p className="mb-1 text-muted">{!ended(f) && timeLeft(f.maturity_date)}</p>{f.admin_status && <Badge value={f.admin_status} />}</div>
          </div>
          <dl className="grid gap-x-6 gap-y-4 text-sm sm:grid-cols-2">
            {rows.map(([k, v]) => <div key={k}><dt className="text-muted">{k}</dt><dd className="break-words font-medium">{v}</dd></div>)}
          </dl>
        </Card>
        {compared.error ? <Card className="mt-6"><LoadError error={compared.error} retry={compared.reload} /></Card> : <Comparison items={compared.data} canRead={can(P.fdrCreate, P.verify)} onRead={refreshDocs} />}</div>
        <div className="lg:col-span-2"><Card>
          <h2 className="px-5 py-4 text-lg font-semibold">Documents</h2>
          {docs.error ? <LoadError error={docs.error} retry={docs.reload} /> : !docs.data ? <Spinner /> : hasDocs ? (
            <ul className="divide-y divide-line border-t border-line">
              {docs.data.map((d) => (
                <li key={d.id} className="flex items-center gap-3 px-5 py-3 text-sm">
                  <FileText size={20} className="shrink-0 text-brand" aria-hidden />
                  <span className="min-w-0 flex-1"><span className="block truncate font-medium" title={d.original_name}>{d.original_name}</span>
                    <span className="text-muted">{fileSize(d.size_bytes)}, {dateTime(d.created_at)}</span></span>
                  <button type="button" aria-label={`Download ${d.original_name}`} className="rounded p-2 text-brand hover:bg-paper" onClick={() => downloadDocument(d).catch(() => toast("The document could not be downloaded.", "error"))}><Download size={18} /></button>
                  {owner && f.verification_status === "draft" && <button type="button" aria-label={`Remove ${d.original_name}`} className="rounded p-2 text-red-700 hover:bg-red-50" onClick={() => setConfirm({ kind: "delete", doc: d })}><Trash2 size={18} /></button>}
                </li>
              ))}
            </ul>
          ) : !editable && <p className="border-t border-line p-6 text-center text-sm text-muted">No documents.</p>}
          {hasDocs && <p className="border-t border-line px-5 py-3 text-xs text-muted">Files passed a basic prototype check, not a real antivirus scan.</p>}
          {editable && <Uploader fdrId={id} onDone={refreshDocs} />}
        </Card>
        {[renewals, releases].map((q) => q.error).filter(Boolean).slice(0, 1).map((e) => <Card key="error" className="mt-6"><LoadError error={e} retry={() => { renewals.reload(); releases.reload(); }} /></Card>)}
        {renewals.data && releases.data && <RequestsCard fdr={f} renewals={renewals.data.items} releases={releases.data.items} onDone={requestDone} />}
        {decisions.error && <Card className="mt-6"><LoadError error={decisions.error} retry={decisions.reload} /></Card>}
        {decisions.data?.length > 0 && <Decisions items={decisions.data} />}</div>
      </div>
      {confirm?.kind === "renew" && <RenewalForm fdr={f} onClose={() => setConfirm(null)} onDone={requestDone} />}
      {confirm?.kind === "release" && <ReleaseForm fdr={f} onClose={() => setConfirm(null)} onDone={requestDone} />}
      {confirm?.kind === "submit" && (
        <Modal title="Submit for verification?" onClose={() => setConfirm(null)}>
          <p className="text-sm">You can't change this receipt or its documents after you submit it, unless it is rejected.</p>
          <div className="mt-5 flex justify-end gap-2"><Button kind="secondary" onClick={() => setConfirm(null)}>Cancel</Button>
            <Button busy={busy} onClick={() => run(() => api.post(`/fdr/${id}/submit`), "Submitted for verification")}>Submit</Button></div>
        </Modal>
      )}
      {confirm?.kind === "delete" && (
        <Modal title="Remove this document?" onClose={() => setConfirm(null)}>
          <p className="break-words text-sm">{confirm.doc.original_name} will be deleted. This can't be undone.</p>
          <div className="mt-5 flex justify-end gap-2"><Button kind="secondary" onClick={() => setConfirm(null)}>Cancel</Button>
            <Button kind="danger" busy={busy} onClick={() => run(() => api.delete(`/documents/${confirm.doc.id}`), "Document removed")}>Remove</Button></div>
        </Modal>
      )}
    </>
  );
}
