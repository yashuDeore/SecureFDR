import { ChevronLeft, ChevronRight, CircleAlert, LoaderCircle, Search, X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { useDebounced } from "../hooks/useFilters.js";
import { label } from "../utils/format.js";

const BUTTON = {
  primary: "bg-brand text-white hover:bg-brand-dark",
  secondary: "border border-line bg-white text-ink hover:bg-paper",
  danger: "bg-red-700 text-white hover:bg-red-800",
  ghost: "text-brand hover:bg-blue-50",
};
export const buttonClass = (kind = "primary") =>
  `inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md px-3.5 py-2 text-sm font-semibold transition-colors disabled:opacity-60 ${BUTTON[kind]}`;

export function Button({ kind, busy, disabled, children, className = "", type = "button", ...rest }) {
  return (
    <button type={type} disabled={disabled || busy} aria-busy={busy || undefined} className={`${buttonClass(kind)} ${className}`} {...rest}>
      {busy && <LoaderCircle size={16} className="animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export const Card = ({ className = "", ...rest }) => <section className={`rounded-lg border border-line bg-white ${className}`} {...rest} />;

export function PageHeader({ title, children, back }) {
  useEffect(() => { document.title = `${title} | SecureFDR`; }, [title]);
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>{back}<h1 className="text-2xl font-semibold">{title}</h1></div>
      <div className="flex flex-wrap gap-2">{children}</div>
    </header>
  );
}

/** Label, control and message, wired together for screen readers. Children receive the ids. */
export function Field({ label: text, error, hint, optional, children }) {
  const id = useId();
  const note = error || hint;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">
        {text}{optional && <span className="font-normal text-muted"> (optional)</span>}
      </label>
      {children({ id, "aria-invalid": error ? true : undefined, "aria-describedby": note ? `${id}-note` : undefined })}
      {note && <p id={`${id}-note`} className={`mt-1 text-sm ${error ? "text-red-700" : "text-muted"}`}>{note}</p>}
    </div>
  );
}

export const TextField = ({ label: text, error, hint, optional, className = "", ...input }) => (
  <Field label={text} error={error} hint={hint} optional={optional}>
    {(a) => <input className={`input ${className}`} required={!optional} {...a} {...input} />}
  </Field>
);

export const TextArea = ({ label: text, error, hint, optional, ...input }) => (
  <Field label={text} error={error} hint={hint} optional={optional}>
    {(a) => <textarea className="input" rows={4} maxLength={2000} required={!optional} {...a} {...input} />}
  </Field>
);

export function PasswordField({ label: text, error, hint, ...input }) {
  const [shown, setShown] = useState(false);
  return (
    <Field label={text} error={error} hint={hint}>
      {(a) => (
        <div className="relative">
          <input className="input pr-16" required type={shown ? "text" : "password"} spellCheck={false} autoCapitalize="none" {...a} {...input} />
          <button type="button" aria-label={shown ? "Hide password" : "Show password"} onClick={() => setShown(!shown)}
            className="absolute inset-y-0 right-0 px-3 text-sm font-semibold text-brand">{shown ? "Hide" : "Show"}</button>
        </div>
      )}
    </Field>
  );
}

const ALERT = { error: "border-red-200 bg-red-50 text-red-900", info: "border-blue-200 bg-blue-50 text-navy-900", warning: "border-amber-300 bg-amber-50 text-amber-950" };
export const Alert = ({ children, tone = "error" }) => children && (
  <div role={tone === "error" ? "alert" : undefined}
    className={`flex items-start gap-2 rounded-md border px-3 py-2.5 text-sm ${ALERT[tone]}`}>
    <CircleAlert size={18} className="mt-px shrink-0" aria-hidden /><div>{children}</div>
  </div>
);

const TONES = {
  gray: "bg-slate-100 text-slate-700", blue: "bg-blue-50 text-blue-800", amber: "bg-amber-50 text-amber-900",
  green: "bg-emerald-50 text-emerald-800", red: "bg-red-50 text-red-800",
};
const TONE_OF = {
  draft: "gray", submitted: "blue", pending_verification: "amber", under_review: "blue", verified: "green", rejected: "red",
  active: "green", expiring_soon: "amber", matured: "red", renewal_pending: "amber", release_requested: "amber",
  pending: "amber", approved: "green", renewed: "gray", released: "gray", closed: "gray",
  low: "gray", medium: "amber", high: "red", critical: "red", success: "green", failure: "amber", denied: "red",
  clean: "green", infected: "red", locked: "red", inactive: "gray",
};
export const Badge = ({ value, children }) => (
  <span className={`inline-block whitespace-nowrap rounded px-2 py-0.5 text-xs font-semibold ${TONES[TONE_OF[value] ?? "gray"]}`}>{children ?? label(value)}</span>
);

export const Spinner = ({ text = "Loading" }) => (
  <div role="status" className="flex items-center justify-center gap-2 p-10 text-sm text-muted"><LoaderCircle size={18} className="animate-spin" aria-hidden />{text}</div>
);

export function LoadError({ error, retry }) {
  return (
    <div className="flex flex-col items-center gap-3 p-10 text-center text-sm">
      <p role="alert">{error.message}</p>
      {error.requestId && <p className="font-mono text-xs text-muted">Request {error.requestId}</p>}
      {retry && <Button kind="secondary" onClick={retry}>Try again</Button>}
    </div>
  );
}

/** A table with its loading, error, empty and paging states. columns: [{ head, cell, right }] */
export function DataTable({ query, columns, empty, page, onPage, rowKey = (r) => r.id }) {
  const { data, error, loading, reload } = query;
  if (error) return <Card><LoadError error={error} retry={reload} /></Card>;
  if (!data) return <Card><Spinner /></Card>;
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  return (
    <Card className="overflow-hidden" aria-busy={loading}>
      {data.items.length === 0 ? <div className="p-10 text-center text-sm text-muted">{empty}</div> : (
        <div className="relative overflow-x-auto">
          <table className={`w-full text-left text-sm transition-opacity ${loading ? "opacity-50" : ""}`}>
            <thead className="border-b border-line bg-paper text-muted">
              <tr>{columns.map((c) => <th key={c.head} scope="col" className={`whitespace-nowrap px-4 py-2.5 font-medium ${c.right ? "text-right" : ""}`}>{c.head}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.items.map((row) => (
                <tr key={rowKey(row)} className="hover:bg-paper/60">
                  {columns.map((c) => <td key={c.head} className={`px-4 py-3 align-top ${c.right ? "whitespace-nowrap text-right tabular-nums" : ""}`}>{c.cell(row)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data.total > 0 && (
        <footer className="flex items-center justify-between border-t border-line px-4 py-2 text-sm text-muted">
          <span>{data.total} {data.total === 1 ? "record" : "records"}</span>
          {pages > 1 && (
            <span className="flex items-center gap-1">
              <button type="button" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)} className="rounded p-1.5 hover:bg-paper disabled:opacity-40"><ChevronLeft size={18} /></button>
              Page {page} of {pages}
              <button type="button" aria-label="Next page" disabled={page >= pages} onClick={() => onPage(page + 1)} className="rounded p-1.5 hover:bg-paper disabled:opacity-40"><ChevronRight size={18} /></button>
            </span>
          )}
        </footer>
      )}
    </Card>
  );
}

export function SearchBox({ value, onChange, placeholder }) {
  const [text, setText] = useDebounced(value, onChange);
  return (
    <div className="relative min-w-56 flex-1">
      <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden />
      <input type="search" aria-label={placeholder} placeholder={placeholder} maxLength={100} value={text} onChange={(e) => setText(e.target.value)} className="input pl-9" />
    </div>
  );
}

export const Select = ({ options, all, value, onChange, name, ...rest }) => (
  <select aria-label={name} value={value} onChange={(e) => onChange(e.target.value)} className="input w-auto" {...rest}>
    {all && <option value="">{all}</option>}
    {options.map((o) => (typeof o === "string" ? <option key={o} value={o}>{label(o)}</option> : <option key={o.value} value={o.value}>{o.label}</option>))}
  </select>
);

/** Built on <dialog>, which provides focus trapping and closing with Escape. */
export function Modal({ title, onClose, children }) {
  const ref = useRef(null);
  const id = useId();
  useEffect(() => {
    const el = ref.current;
    if (!el.open) el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog ref={ref} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); onClose(); }}
      className="m-auto w-[min(34rem,calc(100vw-2rem))] rounded-lg border border-line bg-white p-0 text-ink shadow-xl">
      <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
        <h2 id={id} className="text-lg font-semibold">{title}</h2>
        <button type="button" aria-label="Close" onClick={onClose} className="rounded p-1 text-muted hover:bg-paper"><X size={20} /></button>
      </div>
      <div className="p-5">{children}</div>
    </dialog>
  );
}
