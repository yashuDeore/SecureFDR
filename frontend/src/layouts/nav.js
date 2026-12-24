import { Building2, ChartColumn, ClipboardCheck, FileText, HandCoins, Landmark, LayoutDashboard, RefreshCw, ScrollText, Settings, ShieldAlert, Users } from "lucide-react";

export const P = {
  fdrOwn: "fdr:read_own", fdrAll: "fdr:read_all", fdrCreate: "fdr:create", verify: "fdr:verify", bank: "bank:simulate_check",
  renewalAsk: "renewal:request", renewalDecide: "renewal:decide", releaseAsk: "release:request", releaseDecide: "release:decide",
  instOwn: "institution:read_own", instAll: "institution:read_all", instManage: "institution:manage",
  users: "user:manage", audit: "audit:read", settings: "settings:manage", reports: "report:read_all", security: "security:read",
};

export const NAV = [
  { to: "/dashboard", text: "Dashboard", icon: LayoutDashboard, any: [P.fdrOwn, P.fdrAll] },
  { to: "/verifications", text: "Verification queue", icon: ClipboardCheck, any: [P.verify] },
  { to: "/bank-checks", text: "Bank checks", icon: Landmark, any: [P.bank] },
  { to: "/fdr", text: "Fixed deposits", icon: FileText, any: [P.fdrOwn, P.fdrAll] },
  { to: "/renewals", text: "Renewals", icon: RefreshCw, any: [P.fdrOwn, P.fdrAll] },
  { to: "/releases", text: "Releases", icon: HandCoins, any: [P.fdrOwn, P.fdrAll] },
  { to: "/reports", text: "Reports", icon: ChartColumn, any: [P.fdrOwn, P.reports] },
  { to: "/institutions", text: "Institutions", own: "My institution", icon: Building2, any: [P.instOwn, P.instAll] },
  { to: "/users", text: "Users", icon: Users, any: [P.users] },
  { to: "/security", text: "Security monitoring", icon: ShieldAlert, any: [P.security] },
  { to: "/audit-logs", text: "Audit log", icon: ScrollText, any: [P.audit] },
  { to: "/settings", text: "Settings", icon: Settings, any: [P.settings] },
];

export const homeFor = (user) =>
  NAV.find((item) => item.any.some((p) => user.permissions.includes(p)))?.to ?? "/profile";
