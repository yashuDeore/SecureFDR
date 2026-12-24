import { Alert, Button, PasswordField } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useForm } from "../hooks/useForm.js";
import { api } from "../services/api.js";
import { AuthPage } from "./Login.jsx";

export const mismatch = () => Object.assign(new Error(), {
  response: { status: 422, data: { error: { fields: [{ field: "body.repeat", message: "The passwords do not match" }] } } },
});

export function PasswordForm() {
  const { forget } = useAuth();
  const toast = useToast();
  const form = useForm({ current_password: "", new_password: "", repeat: "" }, async ({ repeat, ...body }) => {
    if (repeat !== body.new_password) throw mismatch();
    await api.post("/auth/change-password", body);
    toast("Password changed. Sign in with the new one.");
    forget();
  });
  return (
    <form onSubmit={form.onSubmit} className="max-w-sm space-y-4">
      <Alert>{form.error?.message}</Alert>
      <PasswordField label="Current password" autoComplete="current-password" maxLength={128} {...form.bind("current_password")} />
      <PasswordField label="New password" autoComplete="new-password" minLength={12} maxLength={128}
        hint="At least 12 characters. A few unrelated words work well." {...form.bind("new_password")} />
      <PasswordField label="Repeat new password" autoComplete="new-password" maxLength={128} {...form.bind("repeat")} />
      <Button type="submit" busy={form.busy}>Change password</Button>
      <p className="text-sm text-muted">This signs you out on every device.</p>
    </form>
  );
}

export default function ChangePassword() {
  const { logout } = useAuth();
  return (
    <AuthPage title="Choose your own password">
      <p className="mb-5 text-sm text-muted">You signed in with a temporary password. Replace it to continue.</p>
      <PasswordForm />
      <button type="button" onClick={() => logout().catch(() => {})} className="mt-5 text-sm font-semibold text-brand">Sign out</button>
    </AuthPage>
  );
}
