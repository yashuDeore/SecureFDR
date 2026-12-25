import axios from "axios";

// The access token lives only in memory. The refresh token is an HttpOnly cookie that scripts cannot read.
let accessToken = null;
let onSessionEnd = () => {};
let onBlocked = () => {};
let refreshing = null;

export const setToken = (token) => { accessToken = token; };
export const setSessionEndHandler = (fn) => { onSessionEnd = fn; };
export const setBlockedHandler = (fn) => { onBlocked = fn; };

export const api = axios.create({ baseURL: "/api", timeout: 30000 });

api.interceptors.request.use((config) => {
  if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
  return config;
});

// Refresh tokens work once. The server treats a second use as theft, so only one refresh may run
// at a time: the shared promise covers this tab and the lock covers other tabs.
export function refresh() {
  refreshing ??= (async () => {
    const call = () => axios.post("/api/auth/refresh", null, { timeout: 15000 });
    const { data } = navigator.locks ? await navigator.locks.request("securefdr-refresh", call) : await call();
    accessToken = data.access_token;
  })().finally(() => { refreshing = null; });
  return refreshing;
}

api.interceptors.response.use(undefined, async (error) => {
  const { config, response } = error;
  if (response?.data?.error?.code === "two_step_required" && config.url !== "/auth/mfa/disable") onBlocked();
  if (response?.status !== 401 || config.retried || config.url === "/auth/login") throw error;
  try {
    await refresh();
  } catch (failure) {
    if (failure.response?.status === 401) {
      accessToken = null;
      onSessionEnd();
    }
    throw error;
  }
  return api({ ...config, retried: true });
});

/** Turn any failure into { message, fields } for display. */
export function readError(error) {
  const body = error.response?.data?.error;
  if (!body) {
    return {
      message: error.response ? "The server could not handle this request." : "Cannot reach the server. Check that the API is running.",
      fields: {},
    };
  }
  const fields = {};
  let general = "";
  for (const { field, message } of body.fields ?? []) {
    const text = message.replace(/^Value error, /, "").replace(/^./, (c) => c.toUpperCase());
    const name = field.replace(/^(body|query|path)\.?/, "");
    if (name) fields[name] = text;
    else general = text;
  }
  const message = general || (Object.keys(fields).length ? "Check the highlighted fields." : body.message);
  return { message, fields, code: body.code, requestId: body.request_id };
}

async function save(path, name, params) {
  try {
    const { data } = await api.get(path, { params, responseType: "blob" });
    const url = URL.createObjectURL(data);
    Object.assign(document.createElement("a"), { href: url, download: name }).click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  } catch (error) {
    // The error body arrives as a file too. Turn it back into JSON so the real message can be shown.
    if (error.response?.data instanceof Blob) error.response.data = await error.response.data.text().then(JSON.parse).catch(() => null);
    throw error;
  }
}

export const downloadDocument = (doc) => save(`/documents/${doc.id}/download`, doc.original_name);

export function downloadReport(filters) {
  const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
  return save("/reports/fdr.csv", `fdr-report-${new Date().toLocaleDateString("en-CA")}.csv`, params);
}
