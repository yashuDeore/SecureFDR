const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 2, trailingZeroDisplay: "stripIfInteger" });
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
  "auth.login": "Sign-in", "auth.logout": "Signed out", "auth.password_change": "Password change", "auth.password_reset": "Password reset by email",
  "auth.password_reset_request": "Password reset requested", "auth.refresh_reuse": "Sign-in token reused",
  "user.create": "User created", "user.update": "User changed", "user.role_change": "Role changed", "user.unlock": "Account unlocked",
  "user.password_reset": "Password reset by an admin", "institution.create": "Institution added", "institution.update": "Institution changed",
  "fdr.create": "Deposit added", "fdr.update": "Deposit changed", "fdr.submit": "Deposit submitted", "fdr.review_start": "Review started",
  "fdr.review_takeover": "Review taken over", "fdr.verify": "Deposit approved", "fdr.reject": "Deposit rejected", "fdr.status_change": "Deposit status updated",
  "bank_check.request": "Bank check requested", "bank_check.answer": "Bank check answered",
  "renewal.request": "Renewal requested", "renewal.decide": "Renewal decided", "release.request": "Release requested", "release.decide": "Release decided",
  "report.download": "Report downloaded", "document.upload": "Document uploaded", "document.read": "Document read automatically",
  "document.download": "Document downloaded", "document.delete": "Document deleted", "access.restricted_field": "Tried to change a protected detail",
};
export const ROLES = {
  institution_admin: "Institution administrator",
  verification_officer: "AICTE verification officer",
  super_admin: "Super administrator",
  bank_verifier: "Bank verification (simulated)",
};

export const label = (code) => NAMES[code] ?? (code ? code.replace(/[_.]/g, " ").replace(/^./, (c) => c.toUpperCase()) : "");

const KEYS = {
  fdr_id: "Deposit", document_id: "Document", institution_id: "Institution", previous_reviewer: "Previous reviewer",
  sha256: "Fingerprint", size: "Size", fields: "Changed", required: "Needs permission", aicte_code: "AICTE code", via: "Done from", by: "Done by",
  is_active: "Active", rows: "Receipts", filters: "Filters", engine: "Read with", bucket: "Limit",
  login_max_failures: "Wrong passwords allowed", login_lock_minutes: "Minutes locked", session_hours: "Hours signed in", review_reminder_days: "Days until a reminder",
  require_staff_mfa: "Two-step sign-in required for staff",
};
const TARGETS = { fdr_records: "Deposit", fdr_documents: "Document", institutions: "Institution", users: "Account" };
const VALUES = {
  is_active: "active status",
  wrong_password: "wrong password", wrong_code: "wrong code", unknown_account: "no such account", locked: "account is locked",
  inactive: "account or institution is switched off", integrity: "file no longer matches its fingerprint", "pdf-text": "text in the PDF",
};
const plain = (v) => {
  if (v === true) return "yes";
  if (v === false) return "no";
  if (Array.isArray(v)) return v.map(plain).join(", ");
  if (typeof v !== "string") return String(v);
  return VALUES[v] ?? ROLES[v] ?? (/^[a-z]+(_[a-z]+)*$/.test(v) ? label(v).toLowerCase() : v);
};

/** The details of a log entry in plain words: [{ text, full }]. Long ids are shortened; `full` keeps the whole value. */
export function describe(detail) {
  const { from, to, target_type: type, target_id: target, ...rest } = detail;
  // User management events name no type: their target is always an account.
  if (target) rest[type ? TARGETS[type] ?? label(type) : "Account"] = target;
  const lines = [];
  if (from != null && to != null) lines.push({ text: `${plain(from)} → ${plain(to)}`.replace(/^./, (c) => c.toUpperCase()) });
  else if (to != null || from != null) lines.push({ text: `${to != null ? "To" : "From"}: ${plain(to ?? from)}` });
  for (const [key, value] of Object.entries(rest)) {
    if (value == null) continue;
    const name = KEYS[key] ?? label(key);
    if (typeof value === "object" && !Array.isArray(value)) {
      if ("from" in value && "to" in value) lines.push({ text: `${name}: ${plain(value.from)} → ${plain(value.to)}` });
      else if (Object.keys(value).length) lines.push({ text: `${name}: ${Object.entries(value).map(([k, v]) => `${(KEYS[k] ?? label(k)).toLowerCase()} ${plain(v)}`).join(", ")}` });
    } else if (key === "size") lines.push({ text: `${name}: ${fileSize(value)}` });
    else if (/^[0-9a-f]{8}[0-9a-f-]{24,}$/.test(value)) lines.push({ text: `${name}: ${value.slice(0, 8)}…`, full: value });
    else lines.push({ text: `${name}: ${plain(value)}` });
  }
  return lines;
}
