import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import "./hermes/prefs"; // applies theme/density/accent to <html> before the first render
import { AppRoutes } from "./App";
import { HxProvider } from "./hermes/HxLayout";

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root");

createRoot(root).render(
  <StrictMode>
    <HxProvider nonceMeta="csp-nonce">
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </HxProvider>
  </StrictMode>,
);
