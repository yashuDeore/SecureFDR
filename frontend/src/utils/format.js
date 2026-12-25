const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2, minimumFractionDigits: 0 });
const day = new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric" });
const moment = new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

export const money = (value) => rupees.format(Number(value));

/** ₹1.5 Cr or ₹12 L, for chart axes. */
export function shortMoney(value) {
  const n = Number(value);
  const fit = (x) => x.toLocaleString("en-IN", { maximumFractionDigits: 1 });
  if (n >= 1e7) return `₹${fit(n / 1e7)} Cr`;
  if (n >= 1e5) return `₹${fit(n / 1e5)} L`;
  return `₹${fit(n)}`;
}

const parts = (iso) => iso.split("-").map(Number);
export const localDate = (iso) => { const [y, m, d] = parts(iso); return new Date(y, m - 1, d ?? 1); };
export const date = (iso) => (iso ? day.format(localDate(iso)) : "None");
export const dateTime = (iso) => (iso ? moment.format(new Date(iso)) : "Never");
export const monthName = (ym, long) => localDate(ym).toLocaleDateString("en-IN", { month: "short", ...(long && { year: "numeric" }) });

export function timeLeft(iso) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const days = Math.round((localDate(iso) - today) / 86400000);
  if (days < 0) return `Matured ${-days} ${days === -1 ? "day" : "days"} ago`;
  if (days === 0) return "Matures today";
  if (days <= 90) return `${days} ${days === 1 ? "day" : "days"} left`;
  const months = Math.round(days / 30.44);
  return months < 24 ? `${months} months left` : `${(months / 12).toFixed(1).replace(".0", "")} years left`;
}

export const ended = (f) => ["renewed", "released", "closed"].includes(f.admin_status);

export const fileSize = (bytes) => (bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`);
const NAMES = {
  pending_verification: "Awaiting verification",
  "login.failed": "Failed sign-in", "login.succeeded": "Signed in", "login.account_locked": "Account locked",
  "access.cross_tenant": "Tried another institution's data", "access.function_denied": "Tried a forbidden action",
  "session.refresh_reuse": "Sign-in token reused", "token.invalid": "Invalid sign-in token",
  "password_reset.requested": "Password reset requested", "password_reset.completed": "Password reset",
  "password_reset.unknown": "Password reset for an unknown account", "password_reset.invalid_link": "Invalid password reset link",
  "settings.update": "Settings changed", "mfa.enabled": "Two-step sign-in turned on", "mfa.disabled": "Two-step sign-in turned off",
  "mfa.backup_code_used": "Backup code used", "auth.mfa_enable": "Two-step sign-in turned on", "auth.mfa_disable": "Two-step sign-in turned off",
  "auth.mfa_setup": "Two-step sign-in setup", "auth.mfa_backup_codes": "New backup codes", "user.mfa_off": "Two-step sign-in turned off by an admin",
  "document.rejected": "Upload refused", "document.integrity_failure": "Document was altered",
};
export const label = (code) => NAMES[code] ?? (code ? code.replace(/[_.]/g, " ").replace(/^./, (c) => c.toUpperCase()) : "");

export const ROLES = {
  institution_admin: "Institution administrator",
  verification_officer: "AICTE verification officer",
  super_admin: "Super administrator",
  bank_verifier: "Bank verification (simulated)",
};
