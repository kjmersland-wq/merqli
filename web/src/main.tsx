import { StrictMode } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/start.css";
import "./styles/guide.css";

const root = document.getElementById("root")!;
const app = (
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>
);

// Public pages are prerendered, so the browser attaches to the existing HTML. The 404 page is
// served for any unknown address, so it is rendered fresh instead (its address never matches).
if (root.hasChildNodes() && root.dataset.static !== "404") hydrateRoot(root, app);
else createRoot(root).render(app);
