import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { Alert, Button, PasswordField } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useForm } from "../hooks/useForm.js";
import { api } from "../services/api.js";
import { mismatch } from "./ChangePassword.jsx";
import { AuthPage } from "./Login.jsx";

export default function ResetPassword() {
  const { user, logout } = useAuth();
  const toast = useToast();
  const go = useNavigate();
  // The token follows a #, which browsers never send to a server.
  const [token] = useState(() => window.location.hash.slice(1));
  const form = useForm({ new_password: "", repeat: "" }, async ({ new_password, repeat }) => {
    if (repeat !== new_password) throw mismatch();
    await api.post("/auth/reset-password", { token, new_password });
    if (user) await logout().catch(() => {});
    toast("Password changed. Sign in with the new one.");
    go("/login", { replace: true });
  });
  const again = <Link to="/forgot-password" className="inline-block text-sm font-semibold text-brand">Ask for a new link</Link>;
  if (token.length < 20) return <AuthPage title="This link is incomplete"><p className="mb-4 text-sm">Copy the whole address from the email, or ask for a new link.</p>{again}</AuthPage>;
  return (
    <AuthPage title="Choose a new password">
      <form onSubmit={form.onSubmit} className="space-y-4">
        <Alert>{form.error?.message}</Alert>
        {form.error?.code === "invalid_link" && again}
        <PasswordField label="New password" autoComplete="new-password" minLength={12} maxLength={128} autoFocus
          hint="At least 12 characters. A few unrelated words work well." {...form.bind("new_password")} />
        <PasswordField label="Repeat new password" autoComplete="new-password" maxLength={128} {...form.bind("repeat")} />
        <Button type="submit" busy={form.busy} className="w-full">Change password</Button>
        <p className="text-sm text-muted">This signs you out on every device.</p>
      </form>
    </AuthPage>
  );
}
