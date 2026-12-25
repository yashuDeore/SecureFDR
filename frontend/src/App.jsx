import { lazy, Suspense } from "react";
import { Link, Navigate, Route, Routes, useLocation } from "react-router";

import ErrorBoundary from "./components/ErrorBoundary.jsx";
import { Card, Spinner } from "./components/ui.jsx";
import { useAuth } from "./context/AuthContext.jsx";
import AppLayout from "./layouts/AppLayout.jsx";
import { P, homeFor } from "./layouts/nav.js";
import ChangePassword from "./pages/ChangePassword.jsx";
import Home from "./pages/Home.jsx";
import { ForgotPassword, Login } from "./pages/Login.jsx";
import ResetPassword from "./pages/ResetPassword.jsx";
import SetUpTwoStep from "./pages/SetUpTwoStep.jsx";

const Dashboard = lazy(() => import("./pages/Dashboard.jsx"));
const FdrList = lazy(() => import("./pages/FdrList.jsx"));
const FdrForm = lazy(() => import("./pages/FdrForm.jsx"));
const FdrDetail = lazy(() => import("./pages/FdrDetail.jsx"));
const VerificationQueue = lazy(() => import("./pages/VerificationQueue.jsx"));
const BankChecks = lazy(() => import("./pages/BankChecks.jsx"));
const Notifications = lazy(() => import("./pages/Notifications.jsx"));
const Reports = lazy(() => import("./pages/Reports.jsx"));
const SecurityOverview = lazy(() => import("./pages/SecurityOverview.jsx"));
const Settings = lazy(() => import("./pages/Settings.jsx"));
const Requests = lazy(() => import("./pages/Requests.jsx"));
const Institutions = lazy(() => import("./pages/Institutions.jsx"));
const Users = lazy(() => import("./pages/Users.jsx"));
const AuditLogs = lazy(() => import("./pages/AuditLogs.jsx"));
const SecurityEvents = lazy(() => import("./pages/SecurityEvents.jsx"));
const Profile = lazy(() => import("./pages/Profile.jsx"));

const Message = ({ title, children }) => (
  <Card className="mx-auto mt-10 max-w-lg p-8 text-center">
    <h1 className="text-xl font-semibold">{title}</h1>
    <p className="mt-2 text-sm text-muted">{children}</p>
    <Link to="/" className="mt-4 inline-block text-sm font-semibold text-brand">Go to the start page</Link>
  </Card>
);

function Need({ any, children }) {
  const { can } = useAuth();
  return can(...any) ? children : <Message title="You can't open this page">Your role does not include it.</Message>;
}

const page = (any, element) => <Need any={any}>{element}</Need>;

export default function App() {
  const { user, ready, left } = useAuth();
  const location = useLocation();

  if (!ready) return <div className="grid min-h-screen place-items-center"><Spinner text="Opening SecureFDR" /></div>;
  if (location.pathname === "/reset-password") return <ResetPassword />;
  if (!user) {
    return (
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="*" element={<Navigate to="/login" replace state={left ? null : { from: location }} />} />
      </Routes>
    );
  }
  if (user.must_change_password) return <ChangePassword forced />;
  if (user.two_step_missing) return <SetUpTwoStep />;
  return (
    <AppLayout>
      <ErrorBoundary key={location.pathname}><Suspense fallback={<Spinner />}>
        <Routes>
          <Route path="/" element={<Navigate to={homeFor(user)} replace />} />
          <Route path="/login" element={<Navigate to={location.state?.from ?? "/"} replace />} />
          <Route path="/dashboard" element={page([P.fdrOwn, P.fdrAll], <Dashboard />)} />
          <Route path="/fdr" element={page([P.fdrOwn, P.fdrAll], <FdrList />)} />
          <Route path="/fdr/new" element={page([P.fdrCreate], <FdrForm />)} />
          <Route path="/fdr/:id" element={page([P.fdrOwn, P.fdrAll], <FdrDetail />)} />
          <Route path="/fdr/:id/edit" element={page([P.fdrCreate], <FdrForm />)} />
          <Route path="/verifications" element={page([P.verify], <VerificationQueue />)} />
          <Route path="/bank-checks" element={page([P.bank], <BankChecks />)} />
          <Route path="/renewals" element={page([P.fdrOwn, P.fdrAll], <Requests key="renewals" kind="renewals" />)} />
          <Route path="/releases" element={page([P.fdrOwn, P.fdrAll], <Requests key="releases" kind="releases" />)} />
          <Route path="/institutions" element={page([P.instOwn, P.instAll], <Institutions />)} />
          <Route path="/users" element={page([P.users], <Users />)} />
          <Route path="/audit-logs" element={page([P.audit], <AuditLogs />)} />
          <Route path="/reports" element={page([P.fdrOwn, P.reports], <Reports />)} />
          <Route path="/security" element={page([P.security], <SecurityOverview />)} />
          <Route path="/security/events" element={page([P.security], <SecurityEvents />)} />
          <Route path="/settings" element={page([P.settings], <Settings />)} />
          <Route path="/notifications" element={<Notifications />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="*" element={<Message title="Page not found">The address may be wrong, or the page may have moved.</Message>} />
        </Routes>
      </Suspense></ErrorBoundary>
    </AppLayout>
  );
}
