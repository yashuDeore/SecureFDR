import { useEffect } from "react";
import { Link } from "react-router";

import { Alert, Button, PasswordField, TextField } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useForm } from "../hooks/useForm.js";
import { Logo } from "../layouts/AppLayout.jsx";

export function AuthPage({ title, children }) {
  useEffect(() => { document.title = `${title} | SecureFDR`; }, [title]);
  return (
    <div className="grid min-h-screen lg:grid-cols-[5fr_6fr]">
      <div className="flex flex-col justify-between bg-navy-900 p-6 text-white lg:p-12">
        <Logo />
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

export function Login() {
  const { login } = useAuth();
  const form = useForm({ email: "", password: "" }, ({ email, password }) => login(email.trim(), password));
  return (
    <AuthPage title="Sign in">
      <form onSubmit={form.onSubmit} className="space-y-4">
        <Alert>{form.error?.message}</Alert>
        <TextField label="Email" type="email" autoComplete="username" autoFocus {...form.bind("email")} />
        <PasswordField label="Password" autoComplete="current-password" maxLength={128} {...form.bind("password")} />
        <Button type="submit" busy={form.busy} className="w-full">Sign in</Button>
      </form>
      <Link to="/forgot-password" className="mt-5 inline-block text-sm font-semibold text-brand">Forgot your password?</Link>
    </AuthPage>
  );
}

export const ForgotPassword = () => (
  <AuthPage title="Forgot your password?">
    <div className="space-y-4 text-sm">
      <p>A super administrator can reset it for you. Contact them and confirm who you are.</p>
      <p>They will give you a temporary password. You choose a new one when you next sign in.</p>
      <p className="text-muted">After 5 wrong passwords an account is locked for 15 minutes. An administrator can unlock it sooner.</p>
      <Link to="/login" className="inline-block font-semibold text-brand">Back to sign in</Link>
    </div>
  </AuthPage>
);
