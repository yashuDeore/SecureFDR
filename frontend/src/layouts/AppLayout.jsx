import { Bell, LogOut, Menu, UserRound, X } from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router";

import icon from "../assets/icon.png";
import { useAuth } from "../context/AuthContext.jsx";
import { useApi } from "../hooks/useApi.js";
import { ROLES } from "../utils/format.js";
import { NAV } from "./nav.js";

export const Logo = () => (
  <span className="flex items-center gap-2.5 text-lg font-semibold text-white">
    <img src={icon} alt="" width="36" height="36" />SecureFDR
  </span>
);

const item = ({ isActive }) =>
  `flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium ${isActive ? "bg-white text-navy-900" : "text-navy-200 hover:bg-navy-800 hover:text-white"}`;

/** The number of unread notices. Pages that change it send a "notices-changed" event. */
function useUnread(pathname) {
  const { data, reload } = useApi("/notifications/unread-count");
  useEffect(() => { reload(); }, [pathname, reload]);
  useEffect(() => {
    const visible = () => document.visibilityState === "visible" && reload();
    const timer = setInterval(visible, 60000);
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("notices-changed", reload);
    return () => { clearInterval(timer); document.removeEventListener("visibilitychange", visible); window.removeEventListener("notices-changed", reload); };
  }, [reload]);
  return data?.unread ?? 0;
}

const Count = ({ n }) => n > 0 && <span className="ml-auto rounded-full bg-red-600 px-2 py-0.5 text-xs font-semibold text-white">{n > 99 ? "99+" : n}<span className="sr-only"> unread</span></span>;

export default function AppLayout({ children }) {
  const { user, can, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const unread = useUnread(pathname);
  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [pathname]);

  return (
    <div className="flex min-h-screen flex-col lg:pl-60">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:px-3 focus:py-2">Skip to content</a>
      <div className="flex items-center justify-between bg-navy-900 px-4 py-3 lg:hidden">
        <Logo />
        <NavLink to="/notifications" aria-label={`Notifications, ${unread} unread`} className="relative ml-auto mr-3 rounded p-1 text-white">
          <Bell aria-hidden />{unread > 0 && <span className="absolute right-0.5 top-0.5 size-2.5 rounded-full bg-red-500 ring-2 ring-navy-900" />}
        </NavLink>
        <button type="button" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} onClick={() => setOpen(!open)} className="rounded p-1 text-white">
          {open ? <X /> : <Menu />}
        </button>
      </div>
      <aside className={`${open ? "flex" : "hidden"} flex-col bg-navy-900 p-3 lg:fixed lg:inset-y-0 lg:left-0 lg:flex lg:w-60`}>
        <div className="mb-6 hidden px-2 pt-2 lg:block"><Logo /></div>
        <nav aria-label="Main" className="flex flex-1 flex-col gap-1">
          {NAV.filter((n) => can(...n.any)).map(({ to, text, own, icon: Icon }) => (
            <NavLink key={to} to={to} className={item}>
              <Icon size={18} aria-hidden />{own && user.institution ? own : text}
            </NavLink>
          ))}
        </nav>
        <div className="mt-6 border-t border-navy-700 pt-3">
          <NavLink to="/notifications" className={(s) => `${item(s)} mb-1`}><Bell size={18} aria-hidden />Notifications<Count n={unread} /></NavLink>
          <NavLink to="/profile" className={item}>
            <UserRound size={18} className="shrink-0" aria-hidden />
            <span className="min-w-0"><span className="block truncate">{user.full_name}</span>
              <span className="block truncate text-xs font-normal opacity-80">{user.institution?.name ?? ROLES[user.role]}</span></span>
          </NavLink>
          <button type="button" onClick={() => logout().catch(() => {})} className={`${item({})} mt-1 w-full`}><LogOut size={18} aria-hidden />Sign out</button>
        </div>
      </aside>
      <main id="main" className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-8 sm:py-8">{children}</main>
      <footer className="border-t border-line px-4 py-4 text-xs text-muted sm:px-8">SecureFDR by YashuDeore. Student project, not affiliated with AICTE or any bank.</footer>
    </div>
  );
}
