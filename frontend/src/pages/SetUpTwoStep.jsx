import { TwoStep } from "../components/TwoStep.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { AuthPage } from "./Login.jsx";

export default function SetUpTwoStep() {
  const { logout, reloadUser } = useAuth();
  return (
    <AuthPage title="One more step">
      <p className="mb-5 text-sm text-muted">Your role needs two-step sign-in. Set it up to continue.</p>
      <TwoStep onSaved={reloadUser} />
      <button type="button" onClick={() => logout().catch(() => {})} className="mt-6 block text-sm font-semibold text-brand">Sign out</button>
    </AuthPage>
  );
}
