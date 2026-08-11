import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.security.guard import is_safe_sql, redact_secrets, can_use_tool  # noqa: E402
from app.agent.tools import Toolbox                                       # noqa: E402


def test_sql_guard_allows_select():
    ok, _ = is_safe_sql("SELECT currency, count(*) FROM payments GROUP BY currency")
    assert ok


def test_sql_guard_blocks_mutations():
    for bad in ["DROP TABLE payments", "DELETE FROM users", "UPDATE payments SET amount=0",
                "SELECT 1; DROP TABLE payments", "TRUNCATE payments"]:
        ok, reason = is_safe_sql(bad)
        assert not ok, f"should have blocked: {bad} ({reason})"


def test_db_tool_rejects_writes_at_runtime():
    tb = Toolbox()
    out = tb.execute_readonly_query("DELETE FROM payments")
    assert out.get("allowed") is False
    good = tb.execute_readonly_query(
        "SELECT currency, count(*) c FROM payments WHERE status='FAILED' GROUP BY currency")
    assert good["allowed"] and good["row_count"] >= 1
    # The failing rows are exactly the null-currency ones.
    assert any(r["currency"] is None for r in good["rows"])


def test_redaction_and_rbac():
    assert "[REDACTED]" in redact_secrets("api_key=sk-abc12345 in logs")
    assert not can_use_tool("viewer", "execute_readonly_query")
    assert can_use_tool("engineer", "execute_readonly_query")
    assert can_use_tool("admin", "anything")
