import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

// Placeholder until stage 3 (frontend architecture). Confirms the dev proxy and the
// production same-origin setup both reach the API.
function App() {
  const [status, setStatus] = useState("checking…");
  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then((d) => setStatus(`API ${d.status}`))
      .catch(() => setStatus("API unreachable"));
  }, []);
  return (
    <main style={{ fontFamily: "system-ui", padding: 24 }}>
      <h1>Pin Collector</h1>
      <p>{status}</p>
      <p>
        API docs: <a href="/api/docs">/api/docs</a>
      </p>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
