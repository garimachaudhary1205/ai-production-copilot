import { useEffect, useState } from "react";
import type { InvestigationResult, Role, ToolCall } from "../types";
import Diff from "./Diff";
import ActionBar from "./ActionBar";

interface InvestigationProps {
  result: InvestigationResult;
  role: Role;
  approver: string;
}

function sevClass(confidence: number): string {
  if (confidence >= 75) return "sev";
  if (confidence >= 40) return "sev warn";
  return "sev low";
}

function argsToText(args: ToolCall["args"]): string {
  if (typeof args === "string") return args;
  try {
    return JSON.stringify(args);
  } catch {
    return "";
  }
}

export default function Investigation({ result, role, approver }: InvestigationProps) {
  const { root_cause: rc, timeline, tool_calls, trace } = result;

  // Animate the confidence bar from 0 to its value on mount / result change.
  const [barWidth, setBarWidth] = useState(0);
  useEffect(() => {
    setBarWidth(0);
    const id = requestAnimationFrame(() => setBarWidth(rc.confidence));
    return () => cancelAnimationFrame(id);
  }, [rc.confidence, result]);

  const totalTokens = trace.input_tokens + trace.output_tokens;

  return (
    <div>
      {/* Root cause */}
      <div className="card">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 12,
          }}
        >
          <span className={sevClass(rc.confidence)}>HIGH · ROOT CAUSE</span>
          <b>Confidence {rc.confidence}%</b>
        </div>
        <div className="confbar">
          <span style={{ width: `${barWidth}%` }} />
        </div>
        <p className="summary" style={{ marginTop: 16 }}>
          {rc.summary}
        </p>
      </div>

      {/* Evidence */}
      <div className="card">
        <h2>Evidence</h2>
        <ul className="ev">
          {rc.evidence.map((e, i) => (
            <li key={i}>
              <span className="tag">{e.source}</span>
              <span>
                <span className="ref">{e.ref}</span>
                <br />
                {e.detail}
              </span>
            </li>
          ))}
        </ul>
      </div>

      {/* Timeline */}
      {timeline.length > 0 && (
        <div className="card">
          <h2>Timeline</h2>
          <ul className="timeline">
            {timeline.map((x, i) => (
              <li key={i}>• {x}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Suggested fix + patch + human-in-the-loop actions */}
      {rc.patch && (
        <div className="card">
          <h2>Suggested Fix — Patch (human approval required)</h2>
          <p>{rc.suggested_fix}</p>
          <Diff patch={rc.patch} />
          <ActionBar patchId={trace.patch_id} role={role} approver={approver} />
        </div>
      )}

      {/* Investigation trace */}
      <div className="card">
        <h2>Investigation Trace</h2>
        <div className="grid">
          <div className="metric">
            <div className="k">Latency</div>
            <div className="v">{(trace.total_latency_ms / 1000).toFixed(2)}s</div>
          </div>
          <div className="metric">
            <div className="k">LLM calls</div>
            <div className="v">{trace.llm_calls}</div>
          </div>
          <div className="metric">
            <div className="k">Tool calls</div>
            <div className="v">{trace.tool_calls}</div>
          </div>
          <div className="metric">
            <div className="k">Tokens</div>
            <div className="v">{totalTokens.toLocaleString()}</div>
          </div>
          <div className="metric">
            <div className="k">Cost</div>
            <div className="v">${(trace.cost_usd || 0).toFixed(4)}</div>
          </div>
        </div>
        <ul className="tools">
          {tool_calls.map((c, i) => (
            <li key={i}>
              <code>{c.tool}</code> — {c.summary}{" "}
              <span className="ref">({c.latency_ms}ms)</span>
              {argsToText(c.args) && (
                <>
                  {" "}
                  <span className="ref">{argsToText(c.args)}</span>
                </>
              )}
            </li>
          ))}
        </ul>
        <div className="muted" style={{ fontSize: 12, marginTop: 12 }}>
          {trace.mode} · {trace.model} · patch {trace.patch_id}
        </div>
      </div>
    </div>
  );
}
