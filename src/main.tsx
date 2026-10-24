import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { AuthProvider } from "./services/auth";
import "./styles/index.css";
import "./styles/redesign.css";
import "./styles/auth.css";
const savedTheme =
  window.localStorage.getItem("medtek-theme") === "dark" ? "dark" : "light";
document.documentElement.dataset.theme = savedTheme;
document.documentElement.style.colorScheme = savedTheme;
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>,
);
