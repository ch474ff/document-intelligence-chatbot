
import { useEffect, useState } from "react";
import "./App.css";

const API_URL = "http://127.0.0.1:8000";

function App() {
  const [apiStatus, setApiStatus] = useState("Checking...");

  useEffect(() => {
    async function checkBackend() {
      try {
        const response = await fetch(`${API_URL}/api/health`);

        if (!response.ok) {
          throw new Error("Backend request failed");
        }

        const data = await response.json();

        setApiStatus(data.status);
      } catch (error) {
        console.error("Backend connection error:", error);
        setApiStatus("Unavailable");
      }
    }

    checkBackend();
  }, []);

  return (
    <div className="app">
      <h1>Document Intelligence</h1>

      <p>Your documents, easier to understand.</p>

      <div className="status">
        <h2>Application Status</h2>

        <p>Frontend: <strong>Running</strong></p>

        <p>
          Backend: <strong>{apiStatus}</strong>
        </p>
      </div>
    </div>
  );
}

export default App;