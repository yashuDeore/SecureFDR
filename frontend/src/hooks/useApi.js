import { useCallback, useEffect, useState } from "react";

import { api, readError } from "../services/api.js";

/** GET a URL and keep the previous data visible while new parameters load. */
export function useApi(url, params) {
  const key = JSON.stringify(params ?? {});
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState((s) => ({ ...s, loading: true }));
    const clean = Object.fromEntries(Object.entries(JSON.parse(key)).filter(([, v]) => v !== "" && v != null));
    api.get(url, { params: clean, signal: controller.signal })
      .then(({ data }) => setState({ data, error: null, loading: false }))
      .catch((e) => {
        if (!controller.signal.aborted) setState({ data: null, error: readError(e), status: e.response?.status, loading: false });
      });
    return () => controller.abort();
  }, [url, key, version]);

  return { ...state, reload: useCallback(() => setVersion((v) => v + 1), []) };
}
