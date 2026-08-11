import { useEffect, useState } from "react";
import { api } from "../api";
import type { Incident, InvestigationResult, Session } from "../types";
import Investigation from "./Investigation";

const EXAMPLES = [
  "Why are payments failing since 2:15 PM?",
  "What changed in the payment service recently?",
  "Is the payment 500 spike an auth problem?",
];

interface DashboardProps {
  session: Session;
}

function sevBadgeClass(severity: string): string {
  const s = severity.toUpperCase();
  if (s === "SEV1" || s === "HIGH") return "sev";
  if (s === "SEV2" || s === "MEDIUM") return "sev warn";
  return "sev low";
}

export default function Dashboard({ session }: DashboardProps) {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [incidentsError, setIncidentsError] = useState<string | null>(null);

  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<InvestigationResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getIncidents()
      .then((data) => {
        if (active) setIncidents(data);
      })
      .catch((err) => {
        if (active) setIncidentsError(err instanceof Error ? err.message : "Failed to load incidents");
      });
    return () => {
      active = false;
    };
  }, []);

  async function investigate(q: string) {
    const trimmed = q.trim();
    if (!trimmed || loading) return;
    setQuestion(trimmed);
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.investigate(trimmed);
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Investigation failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      {/* Active incidents */}
      <div className="card">
        <h2>Active Incidents</h2>
        {incidentsError && <div className="err">{incidentsError}</div>}
        {!incidentsError && incidents.length === 0 && (
          <div className="muted" style={{ fontSize: 13 }}>
            No active incidents.
          </div>
        )}
        <ul className="incidents">
          {incidents.map((inc) => (
            <li key={inc.id}>
              <span className={sevBadgeClass(inc.severity)}>{inc.severity}</span>
              <span className="ititle">
                <div className="t">{inc.title}</div>
                <div className="meta">
                  <span className="id">{inc.id}</span> · {inc.service}
                </div>
              </span>
              <span className="status">{inc.status}</span>
            </li>
          ))}
        </ul>
      </div>

      {/* Ask box */}
      <div className="ask">
        <input
          value={question}
          placeholder="e.g. Why are payments failing since 2:15 PM?"
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") investigate(question);
          }}
        />
        <button disabled={loading} onClick={() => investigate(question)}>
          {loading ? <span className="spin" /> : "Investigate"}
        </button>
      </div>

      <div className="examples">
        {EXAMPLES.map((ex) => (
          <button key={ex} onClick={() => investigate(ex)}>
            {ex}
          </button>
        ))}
      </div>

      {/* Output */}
      {loading && (
        <div className="card">
          <span className="spin" />{" "}
          <span className="muted">
            Investigating — searching logs, code, docs, commits &amp; past incidents…
          </span>
        </div>
      )}

      {error && !loading && <div className="card err">Error: {error}</div>}

      {result && !loading && (
        <Investigation result={result} role={session.role} approver={session.username} />
      )}
    </>
  );
}
