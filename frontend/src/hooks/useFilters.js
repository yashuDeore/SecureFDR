import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";

/** Filters kept in the address bar, so a filtered list survives reload and can be bookmarked. */
export function useFilters(names) {
  const [search, setSearch] = useSearchParams();
  const filters = Object.fromEntries(names.map((n) => [n, search.get(n) ?? ""]));
  const page = Math.max(1, Number.parseInt(search.get("page") ?? "1", 10) || 1);
  const set = (name, value) => setSearch((old) => {
    const next = new URLSearchParams(old);
    if (value) next.set(name, value);
    else next.delete(name);
    if (name !== "page") next.delete("page");
    return next;
  }, { replace: true });
  return { filters, page, set };
}

export function useDebounced(value, onChange, delay = 300) {
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);
  useEffect(() => {
    if (text === value) return undefined;
    const timer = setTimeout(() => onChange(text), delay);
    return () => clearTimeout(timer);
  }, [text]); // eslint-disable-line react-hooks/exhaustive-deps
  return [text, setText];
}
