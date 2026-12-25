import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";

import App from "./App.jsx";
import { AuthProvider } from "./context/AuthContext.jsx";
import { ToastProvider } from "./context/ToastContext.jsx";
import "./index.css";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    {import.meta.env.VITE_DEMO === "true" && (
      <p role="note" className="bg-amber-100 px-4 py-2 text-center text-sm text-amber-950">
        Demo copy of a student project. All data is invented and no bank is connected. Do not enter real details.
      </p>
    )}
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <App />
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  </StrictMode>,
);
