import { useState } from "react";

import { readError } from "../services/api.js";

/** Form values, server-side field errors and a guard against double submission. */
export function useForm(initial, submit) {
  const [values, setValues] = useState(initial);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (name, value) => {
    setValues((v) => ({ ...v, [name]: value }));
    setError((e) => (e?.fields[name] ? { ...e, fields: { ...e.fields, [name]: undefined } } : e));
  };
  return {
    values, set, busy, error,
    bind: (name) => ({ name, value: values[name], error: error?.fields[name], onChange: (e) => set(name, e.target.value) }),
    async onSubmit(event) {
      event.preventDefault();
      if (busy) return;
      setBusy(true);
      setError(null);
      try {
        await submit(values);
      } catch (e) {
        setError(readError(e));
      } finally {
        setBusy(false);
      }
    },
  };
}
