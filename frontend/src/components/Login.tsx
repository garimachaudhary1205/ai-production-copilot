import { useState, type FormEvent } from "react";
import { api, setToken } from "../api";
import type { Session } from "../types";

interface LoginProps {
  onLogin: (session: Session) => void;
}

export default function Login({ onLogin }: LoginProps) {
  const [username, setUsername] = useState("engineer");
  const [password, setPassword] = useState("engineer");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api.login(username.trim(), password);
      setToken(res.token);
      onLogin({ token: res.token, role: res.role, username: username.trim() });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-wrap">
      <form className="login-card" onSubmit={handleSubmit}>
        <div className="brand">
          <span style={{ fontSize: 22 }}>🛠️</span>
          <h1>AI Production Engineering Copilot</h1>
        </div>
        <p className="sub">Sign in to investigate production incidents.</p>

        <div className="field">
          <label htmlFor="username">Username</label>
          <input
            id="username"
            value={username}
            autoComplete="username"
            onChange={(e) => setUsername(e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            value={password}
            autoComplete="current-password"
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>

        <button className="submit" type="submit" disabled={loading}>
          {loading ? <span className="spin" /> : "Sign in"}
        </button>

        {error && <div className="err">{error}</div>}

        <div className="demo">
          Demo users:
          <br />
          <code>engineer / engineer</code> — ENGINEER
          <br />
          <code>admin / admin</code> — ADMIN
          <br />
          <code>viewer / viewer</code> — VIEWER (read-only)
        </div>
      </form>
    </div>
  );
}
