import { Copy } from "lucide-react";
import { useState } from "react";

import { useToast } from "../context/ToastContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { useForm } from "../hooks/useForm.js";
import { api } from "../services/api.js";
import { Alert, Badge, Button, LoadError, Modal, PasswordField, Spinner, TextField } from "./ui.jsx";

// No number keyboard by default: backup codes contain letters.
export const CodeField = (props) => (
  <TextField label="6-digit code" autoComplete="one-time-code" minLength={6} maxLength={20} spellCheck={false} className="max-w-48 font-mono text-lg tracking-widest" {...props} />
);

const Buttons = ({ form, onCancel, danger, children }) => (
  <div className="flex justify-end gap-2"><Button kind="secondary" onClick={onCancel}>Cancel</Button><Button type="submit" kind={danger ? "danger" : "primary"} busy={form.busy}>{children}</Button></div>
);

function AskPassword({ onDone, onCancel }) {
  const form = useForm({ password: "" }, async (v) => onDone((await api.post("/auth/mfa/setup", v)).data));
  return (
    <form onSubmit={form.onSubmit} className="space-y-4">
      <Alert>{form.error?.message}</Alert>
      <p className="text-sm">You need an authenticator app on your phone, such as Google Authenticator or Microsoft Authenticator.</p>
      <PasswordField label="Your password" autoComplete="current-password" maxLength={128} autoFocus {...form.bind("password")} />
      <Buttons form={form} onCancel={onCancel}>Continue</Buttons>
    </form>
  );
}

function Scan({ setup, onDone, onCancel }) {
  const form = useForm({ code: "" }, async (v) => onDone((await api.post("/auth/mfa/enable", v)).data.backup_codes));
  return (
    <form onSubmit={form.onSubmit} className="space-y-4">
      <Alert>{form.error?.message}</Alert>
      <p className="text-sm">In the app, add an account and scan this picture.</p>
      <img src={setup.qr} alt="QR code for your authenticator app" className="mx-auto w-56 rounded-md border border-line bg-white" />
      <details className="text-sm"><summary className="cursor-pointer font-semibold text-brand">Can't scan it?</summary>
        <p className="mt-2">Type this key into the app instead:</p>
        <p className="mt-1 select-all break-all rounded-md bg-paper p-2 font-mono">{setup.secret.match(/.{1,4}/g).join(" ")}</p>
      </details>
      <CodeField label="Code shown in the app" inputMode="numeric" autoFocus {...form.bind("code")} />
      <Buttons form={form} onCancel={onCancel}>Turn on</Buttons>
    </form>
  );
}

function Codes({ codes, onDone }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="space-y-4">
      <p className="text-sm">If you lose your phone, sign in with one of these codes. Each works once. They are shown only now, so save them somewhere safe.</p>
      <ul className="grid select-all grid-cols-2 gap-2 rounded-md bg-paper p-4 text-center font-mono">{codes.map((c) => <li key={c}>{c}</li>)}</ul>
      <div className="flex justify-end gap-2">
        <Button kind="secondary" onClick={() => navigator.clipboard.writeText(codes.join("\n")).then(() => setCopied(true), () => {})}><Copy size={16} aria-hidden />{copied ? "Copied" : "Copy codes"}</Button>
        <Button onClick={onDone}>I have saved them</Button>
      </div>
    </div>
  );
}

function Confirm({ text, button, danger, path, onDone, onCancel }) {
  const form = useForm({ password: "", code: "" }, async (v) => onDone((await api.post(path, v)).data));
  return (
    <form onSubmit={form.onSubmit} className="space-y-4">
      <Alert>{form.error?.message}</Alert>
      <p className="text-sm">{text}</p>
      <PasswordField label="Your password" autoComplete="current-password" maxLength={128} autoFocus {...form.bind("password")} />
      <CodeField label="Code from the app, or a backup code" {...form.bind("code")} />
      <Buttons form={form} onCancel={onCancel} danger={danger}>{button}</Buttons>
    </form>
  );
}

export function TwoStep({ onSaved }) {
  const { data, error, reload } = useApi("/auth/mfa");
  const toast = useToast();
  const [view, setView] = useState(null);
  const [setup, setSetup] = useState(null);
  const [codes, setCodes] = useState(null);
  const close = () => { setView(null); setSetup(null); setCodes(null); reload(); };
  const finish = () => { close(); onSaved?.(); };
  const show = (list) => { setCodes(list); setView("codes"); };
  if (error) return <LoadError error={error} retry={reload} />;
  if (!data) return <Spinner />;
  return (
    <>
      <div className="mb-3 flex items-center justify-between gap-3"><h2 className="text-lg font-semibold">Two-step sign-in</h2><Badge value={data.enabled ? "active" : "inactive"}>{data.enabled ? "On" : "Off"}</Badge></div>
      {data.enabled ? (
        <>
          <p className="text-sm">Signing in needs your password and a code from your phone.</p>
          <p className="mt-2 text-sm text-muted">{data.backup_codes_left} of 10 backup codes left.</p>
          {data.backup_codes_left < 3 && <div className="mt-3"><Alert tone="warning">Create new backup codes before you run out.</Alert></div>}
          <div className="mt-4 flex flex-wrap gap-2"><Button kind="secondary" onClick={() => setView("renew")}>New backup codes</Button><Button kind="secondary" onClick={() => setView("off")}>Turn off</Button></div>
        </>
      ) : (
        <>
          <p className="text-sm">Add a code from your phone to your password, so that a stolen password is not enough to sign in.</p>
          <Button className="mt-4" onClick={() => setView("password")}>Turn on</Button>
        </>
      )}
      {view === "password" && <Modal title="Turn on two-step sign-in" onClose={close}><AskPassword onCancel={close} onDone={(d) => { setSetup(d); setView("scan"); }} /></Modal>}
      {view === "scan" && <Modal title="Connect your app" onClose={close}><Scan setup={setup} onCancel={close} onDone={(list) => { toast("Two-step sign-in is on"); show(list); }} /></Modal>}
      {view === "codes" && <Modal title="Save your backup codes" onClose={finish}><Codes codes={codes} onDone={finish} /></Modal>}
      {view === "renew" && <Modal title="New backup codes" onClose={close}><Confirm path="/auth/mfa/backup-codes" text="Your old backup codes stop working." button="Create codes" onCancel={close} onDone={(d) => show(d.backup_codes)} /></Modal>}
      {view === "off" && <Modal title="Turn off two-step sign-in" onClose={close}><Confirm danger path="/auth/mfa/disable" text="After this, your password alone is enough to sign in." button="Turn off" onCancel={close} onDone={() => { toast("Two-step sign-in is off"); close(); }} /></Modal>}
    </>
  );
}
