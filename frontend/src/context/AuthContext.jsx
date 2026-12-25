import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { api, refresh, setBlockedHandler, setSessionEndHandler, setToken } from "../services/api.js";

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);
  // True after a deliberate sign-out, so the next person is not sent to the last person's page.
  const [left, setLeft] = useState(false);

  const loadUser = useCallback(async () => setUser((await api.get("/auth/me")).data), []);

  useEffect(() => {
    setSessionEndHandler(() => setUser(null));
    // An administrator may start to require two-step sign-in while someone is working.
    setBlockedHandler(() => loadUser().catch(() => {}));
    // After a page reload the token is gone from memory, but the cookie can restore the session.
    refresh().then(loadUser).catch(() => {}).finally(() => setReady(true));
  }, [loadUser]);

  const value = useMemo(() => ({
    user,
    ready,
    left,
    reloadUser: loadUser,
    // Only decides what to show. The server checks every request itself.
    can: (...permissions) => permissions.some((p) => user?.permissions.includes(p)),
    async login(email, password, code) {
      const { data } = await api.post("/auth/login", { email, password, code });
      setToken(data.access_token);
      await loadUser();
      setLeft(false);
    },
    async logout() {
      try {
        await api.post("/auth/logout");
      } finally {
        setLeft(true);
        setToken(null);
        setUser(null);
      }
    },
    forget() {
      setLeft(true);
      setToken(null);
      setUser(null);
    },
  }), [user, ready, left, loadUser]);

  return <AuthContext value={value}>{children}</AuthContext>;
}
