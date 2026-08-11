import { useState } from "react";
import Login from "./components/Login";
import Dashboard from "./components/Dashboard";
import { clearToken } from "./api";
import type { Session } from "./types";

export default function App() {
  const [session, setSession] = useState<Session | null>(null);

  function logout() {
    clearToken();
    setSession(null);
  }

  if (!session) {
    return <Login onLogin={setSession} />;
  }

  return (
    <>
      <header>
        <span style={{ fontSize: 20 }}>🛠️</span>
        <h1>AI Production Engineering Copilot</h1>
        <span className="spacer" />
        <span className="pill role">{session.role}</span>
        <span className="pill">{session.username}</span>
        <button className="linkbtn" onClick={logout}>
          Sign out
        </button>
      </header>
      <main>
        <Dashboard session={session} />
      </main>
    </>
  );
}
