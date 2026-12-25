import { TwoStep } from "../components/TwoStep.jsx";
import { Card, PageHeader } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { ROLES } from "../utils/format.js";
import { PasswordForm } from "./ChangePassword.jsx";

export default function Profile() {
  const { user } = useAuth();
  const rows = [["Name", user.full_name], ["Email", user.email], ["Role", ROLES[user.role]], ["Institution", user.institution?.name]];
  return (
    <>
      <PageHeader title="Profile" />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Card className="p-6">
          <h2 className="mb-4 text-lg font-semibold">Your account</h2>
          <dl className="space-y-3 text-sm">
            {rows.filter(([, v]) => v).map(([k, v]) => <div key={k}><dt className="text-muted">{k}</dt><dd className="break-words font-medium">{v}</dd></div>)}
          </dl>
          <p className="mt-5 text-sm text-muted">A super administrator can correct these details.</p>
        </Card>
        <Card className="p-6"><TwoStep /></Card>
        <Card className="p-6"><h2 className="mb-4 text-lg font-semibold">Change password</h2><PasswordForm /></Card>
      </div>
    </>
  );
}
