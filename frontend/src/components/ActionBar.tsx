import { useState } from "react";
import { api } from "../api";
import type { Role, TestResults } from "../types";

interface ActionBarProps {
  patchId: string;
  role: Role;
  approver: string;
}

type Phase = "idle" | "tested" | "approved" | "pr_created";

export default function ActionBar({ patchId, role, approver }: ActionBarProps) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [tests, setTests] = useState<TestResults | null>(null);
  const [approvedBy, setApprovedBy] = useState<string | null>(null);
  const [prUrl, setPrUrl] = useState<string | null>(null);

  const isViewer = role === "VIEWER";

  async function run<T>(fn: () => Promise<T>, after: (res: T) => void) {
    setBusy(true);
    setError(null);
    try {
      after(await fn());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setBusy(false);
    }
  }

  const testsPassed = tests?.ok ?? false;

  return (
    <div>
      <div className="actionbar">
        <button
          className="primary"
          disabled={busy || phase !== "idle"}
          onClick={() =>
            run(
              () => api.runTests(patchId),
              (res) => {
                setTests(res.tests);
                if (res.tests.ok) setPhase("tested");
              }
            )
          }
        >
          {busy && phase === "idle" ? <span className="spin" /> : "Run Tests"}
        </button>

        <button
          className="approve"
          disabled={busy || isViewer || phase !== "tested" || !testsPassed}
          title={isViewer ? "Viewers cannot approve patches" : undefined}
          onClick={() =>
            run(
              () => api.approve(patchId, approver),
              (res) => {
                setApprovedBy(res.approved_by);
                setPhase("approved");
              }
            )
          }
        >
          {busy && phase === "tested" ? <span className="spin" /> : "Approve"}
        </button>

        <button
          className="pr"
          disabled={busy || isViewer || phase !== "approved"}
          title={isViewer ? "Viewers cannot create PRs" : undefined}
          onClick={() =>
            run(
              () => api.createPr(patchId),
              (res) => {
                setPrUrl(res.pr_url);
                setPhase("pr_created");
              }
            )
          }
        >
          {busy && phase === "approved" ? <span className="spin" /> : "Create PR"}
        </button>

        {isViewer && (
          <span className="muted" style={{ fontSize: 12.5 }}>
            Read-only role — approval &amp; PR creation disabled.
          </span>
        )}
      </div>

      {tests && (
        <div className="stepnote">
          Tests:{" "}
          <span className={tests.ok ? "ok" : "bad"}>
            {tests.passed} passed, {tests.failed} failed
          </span>{" "}
          in {tests.duration_s}s
          {!tests.ok && " — fix failing tests before approval."}
        </div>
      )}

      {approvedBy && (
        <div className="stepnote">
          Patch approved by <span className="ok">{approvedBy}</span>.
        </div>
      )}

      {prUrl && (
        <div className="stepnote">
          Pull request created:{" "}
          <a href={prUrl} target="_blank" rel="noreferrer">
            {prUrl}
          </a>
        </div>
      )}

      {error && <div className="err">{error}</div>}
    </div>
  );
}
