import { useEffect, useState } from "react";
import { Link } from "react-router";

import fullLogo from "../assets/logo.webp";
import { CodeField } from "../components/TwoStep.jsx";
import { Alert, Button, PasswordField, TextField } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useForm } from "../hooks/useForm.js";
import { Logo } from "../layouts/AppLayout.jsx";
import { api } from "../services/api.js";

export function AuthPage({ title, children }) {
  useEffect(() => { document.title = `${title} | SecureFDR`; }, [title]);
  return (
    <div className="grid min-h-screen lg:grid-cols-[5fr_6fr]">
      <div className="flex flex-col justify-between bg-navy-900 p-6 text-white lg:p-12">
        <Link to="/" aria-label="SecureFDR, home page" className="self-start">
          <span className="lg:hidden"><Logo /></span>
          <img src={fullLogo} alt="" width="960" height="263" className="hidden h-auto w-80 lg:block" />
        </Link>
        <div className="hidden max-w-md lg:block">
          <p className="text-4xl font-semibold leading-tight">Every institutional deposit, accounted for.</p>
          <p className="mt-4 text-navy-200">Submit fixed deposit receipts, follow their verification and see what matures next.</p>
        </div>
        <p className="mt-3 text-xs text-navy-200">Portfolio project with demo data. Not affiliated with AICTE or any bank.</p>
      </div>
      <main className="flex items-start justify-center p-6 pt-12 lg:items-center lg:pt-6">
        <div className="w-full max-w-sm"><h1 className="mb-6 text-2xl font-semibold">{title}</h1>{children}</div>
      </main>
    </div>
  );
}

/** The password stays in this page's memory until the code is entered, because the server wants both together. */
function CodeStep({ email, password, onBack }) {
  const { login } = useAuth();
  const form = useForm({ code: "" }, async ({ code }) => {
    try {
      await login(email, password, code);
    } catch (e) {
      const reply = e.response?.data?.error;
      if (reply?.code !== "invalid_credentials") throw e;
      onBack(reply.message); // locked after too many wrong codes
    }
  });
  return (
    <AuthPage title="Enter your code">
      <form onSubmit={form.onSubmit} className="space-y-4">
        <Alert>{form.error?.message}</Alert>
        <p className="text-sm">Open the authenticator app on your phone. Lost your phone? Use a backup code.</p>
        <CodeField label="Code" autoFocus {...form.bind("code")} />
        <Button type="submit" busy={form.busy} className="w-full">Sign in</Button>
      </form>
      <button type="button" onClick={() => onBack("")} className="mt-5 text-sm font-semibold text-brand">Back</button>
    </AuthPage>
  );
}

export function Login() {
  const { login } = useAuth();
  const [step, setStep] = useState({});
  const form = useForm({ email: "", password: "" }, async ({ email, password }) => {
    setStep({});
    try {
      await login(email.trim(), password);
    } catch (e) {
      if (e.response?.data?.error?.code !== "code_required") throw e;
      setStep({ code: true });
    }
  });
  if (step.code) {
    return <CodeStep email={form.values.email.trim()} password={form.values.password} onBack={(message) => { form.set("password", ""); setStep({ message }); }} />;
  }
  return (
    <AuthPage title="Sign in">
      <form onSubmit={form.onSubmit} className="space-y-4">
        <Alert>{form.error?.message || step.message}</Alert>
        <TextField label="Email" type="email" autoComplete="username" autoFocus {...form.bind("email")} />
        <PasswordField label="Password" autoComplete="current-password" maxLength={128} {...form.bind("password")} />
        <Button type="submit" busy={form.busy} className="w-full">Sign in</Button>
      </form>
      <Link to="/forgot-password" className="mt-5 inline-block text-sm font-semibold text-brand">Forgot your password?</Link>
    </AuthPage>
  );
}

export function ForgotPassword() {
  const [sent, setSent] = useState(false);
  const form = useForm({ email: "" }, async ({ email }) => {
    await api.post("/auth/forgot-password", { email: email.trim() });
    setSent(true);
  });
  return (
    <AuthPage title={sent ? "Check your email" : "Forgot your password?"}>
      {sent ? (
        <p role="status" className="text-sm">If an account uses <span className="font-medium [overflow-wrap:anywhere]">{form.values.email}</span>, we sent it a link to choose a new password. The link works once, for 30 minutes.</p>
      ) : (
        <form onSubmit={form.onSubmit} className="space-y-4">
          <Alert>{form.error?.message}</Alert>
          <p className="text-sm">Enter your email and we'll send you a link to choose a new password.</p>
          <TextField label="Email" type="email" autoComplete="username" autoFocus {...form.bind("email")} />
          <Button type="submit" busy={form.busy} className="w-full">Send the link</Button>
        </form>
      )}
      <p className="mt-5 text-sm text-muted">No email? A super administrator can also reset your password.</p>
      <Link to="/login" className="mt-3 inline-block text-sm font-semibold text-brand">Back to sign in</Link>
    </AuthPage>
  );
}
