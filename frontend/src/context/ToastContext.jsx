import { CircleAlert, CircleCheck } from "lucide-react";
import { createContext, useCallback, useContext, useState } from "react";

const ToastContext = createContext(() => {});
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const show = useCallback((message, kind = "success") => {
    const id = Math.random();
    setToasts((list) => [...list, { id, message, kind }]);
    setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), 5000);
  }, []);
  return (
    <ToastContext value={show}>
      {children}
      <div role="status" className="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex flex-col items-end gap-2">
        {toasts.map((t) => (
          <div key={t.id} className="flex max-w-sm items-center gap-2 rounded-md bg-navy-950 px-4 py-3 text-sm text-white shadow-lg">
            {t.kind === "error" ? <CircleAlert size={18} className="shrink-0 text-red-300" /> : <CircleCheck size={18} className="shrink-0 text-emerald-300" />}
            {t.message}
          </div>
        ))}
      </div>
    </ToastContext>
  );
}
