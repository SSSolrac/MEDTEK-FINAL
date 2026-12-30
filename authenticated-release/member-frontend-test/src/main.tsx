import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import AppErrorBoundary from "./components/AppErrorBoundary";
import { AuthProvider } from "./services/auth";
import "./styles/index.css";
import "./styles/redesign.css";
import "./styles/auth.css";
let savedTheme: "dark" | "light" = "light";
try {
  if (window.localStorage.getItem("medtek-theme") === "dark") savedTheme = "dark";
} catch {
  // The app can run with browser storage disabled.
}
document.documentElement.dataset.theme = savedTheme;
document.documentElement.style.colorScheme = savedTheme;
const currentUrl = new URL(window.location.href);
if (currentUrl.searchParams.has("__medtek_refresh")) {
  currentUrl.searchParams.delete("__medtek_refresh");
  window.history.replaceState(window.history.state, "", currentUrl.toString());
}
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <AppErrorBoundary>
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
    </AppErrorBoundary>
  </React.StrictMode>,
);
