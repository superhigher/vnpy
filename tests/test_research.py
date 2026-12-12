from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import polars as pl
import pytest

from vnpy.research import ResearchDataService, create_top_k_proposal
from vnpy.research.agent import ClaudeResearchAgent, TOOL_SCHEMAS
from vnpy.trader.constant import Exchange, Interval
from vnpy.trader.database import BarOverview
from vnpy.trader.object import BarData


def make_signal_rows() -> list[dict]:
    """Create two dates where an old outlier must not enter the proposal."""
    old = datetime(2026, 1, 5)
    latest = datetime(2026, 1, 6)
    return [
        {"datetime": old, "vt_symbol": "OLD.SSE", "signal": 100.0},
        {"datetime": latest, "vt_symbol": "B.SSE", "signal": 0.8},
        {"datetime": latest, "vt_symbol": "A.SSE", "signal": 0.9},
        {"datetime": latest, "vt_symbol": "C.SSE", "signal": 0.7}
    ]


def test_top_k_proposal_uses_latest_signals_and_is_not_executable() -> None:
    """Select only the latest top-k rows and retain deterministic provenance."""
    created_at = datetime(2026, 1, 7, tzinfo=timezone.utc)
    proposal = create_top_k_proposal(
        "demo",
        make_signal_rows(),
        top_k=2,
        cash_ratio=0.9,
        signal_sha256="a" * 64,
        created_at=created_at
    )

    assert proposal.status == "draft"
    assert proposal.executable is False
    assert proposal.as_of == "2026-01-06T00:00:00"
    assert [target.vt_symbol for target in proposal.targets] == ["A.SSE", "B.SSE"]
    assert [target.target_weight for target in proposal.targets] == [0.45, 0.45]
    assert proposal.signal_sha256 == "a" * 64
    assert proposal.created_at == created_at.isoformat()

    same = create_top_k_proposal(
        "demo",
        make_signal_rows(),
        top_k=2,
        cash_ratio=0.9,
        signal_sha256="a" * 64,
        created_at=created_at
    )
    assert proposal.proposal_id == same.proposal_id
    assert '"executable": false' in proposal.to_json()


def test_top_k_proposal_filters_threshold_and_invalid_latest_values() -> None:
    """Filter at the latest timestamp without falling back to stale data."""
    rows = make_signal_rows()
    rows[-1]["signal"] = float("nan")
    proposal = create_top_k_proposal("demo", rows, top_k=10, min_signal=0.75)
    assert [target.vt_symbol for target in proposal.targets] == ["A.SSE", "B.SSE"]
    assert any("Ignored 1" in warning for warning in proposal.warnings)

    with pytest.raises(ValueError, match="No valid signals"):
        create_top_k_proposal(
            "demo",
            [{"datetime": datetime(2026, 1, 7), "vt_symbol": "X.SSE", "signal": None}],
            signal_sha256="b" * 64
        )


def test_top_k_proposal_rejects_duplicates_and_invalid_parameters() -> None:
    """Reject ambiguous rows and unsafe allocation parameters."""
    latest = datetime(2026, 1, 6)
    duplicate_rows = [
        {"datetime": latest, "vt_symbol": "A.SSE", "signal": 0.9},
        {"datetime": latest, "vt_symbol": "A.SSE", "signal": 0.8}
    ]
    with pytest.raises(ValueError, match="Duplicate"):
        create_top_k_proposal("demo", duplicate_rows)
    with pytest.raises(ValueError, match="top_k"):
        create_top_k_proposal("demo", make_signal_rows(), top_k=0)
    with pytest.raises(ValueError, match="cash_ratio"):
        create_top_k_proposal("demo", make_signal_rows(), cash_ratio=1.1)


def test_signal_service_reads_parquet_without_touching_database(tmp_path) -> None:
    """Read an existing signal directly without constructing AlphaLab or a database."""
    signal_path = tmp_path / "signal"
    signal_path.mkdir()
    pl.DataFrame(make_signal_rows()).write_parquet(signal_path / "demo.parquet")
    (signal_path / "unsafe.pkl").write_bytes(b"not a signal")

    database = Mock()
    service = ResearchDataService(database=database, lab_path=tmp_path)
    assert service.list_signals() == ["demo"]

    proposal = service.create_signal_proposal("demo", top_k=2)
    assert len(proposal.signal_sha256) == 64
    assert [target.vt_symbol for target in proposal.targets] == ["A.SSE", "B.SSE"]
    database.get_bar_overview.assert_not_called()
    database.load_bar_data.assert_not_called()

    with pytest.raises(ValueError, match="plain file name"):
        service.create_signal_proposal("../demo")


def test_database_reads_are_bounded_and_fail_on_invalid_prices() -> None:
    """Return valid bars but reject zero-price data instead of substituting it."""
    database = Mock()
    database.get_bar_overview.return_value = [BarOverview(
        symbol="600000",
        exchange=Exchange.SSE,
        interval=Interval.DAILY,
        count=2,
        start=datetime(2026, 1, 1),
        end=datetime(2026, 1, 2)
    )]
    service = ResearchDataService(database=database)
    overview = service.get_bar_overview()
    assert overview[0]["vt_symbol"] == "600000.SSE"
    assert overview[0]["interval"] == "d"

    def make_bar(day: int, close: float) -> BarData:
        return BarData(
            gateway_name="TEST",
            symbol="600000",
            exchange=Exchange.SSE,
            datetime=datetime(2026, 1, 1) + timedelta(days=day),
            interval=Interval.DAILY,
            open_price=close,
            high_price=close + 1,
            low_price=close - 1,
            close_price=close,
            volume=100
        )

    database.load_bar_data.return_value = [make_bar(1, 11), make_bar(0, 10)]
    bars = service.get_bars(
        "600000.SSE", "d", "2026-01-01", "2026-01-03", limit=1
    )
    assert len(bars) == 1
    assert bars[0]["close"] == 11

    database.load_bar_data.return_value = [make_bar(0, 0)]
    with pytest.raises(ValueError, match="Invalid OHLC"):
        service.get_bars("600000.SSE", "d", "2026-01-01", "2026-01-03")


class FakeMessages:
    """Replay deterministic SDK responses without network or credentials."""

    def __init__(self, responses: list) -> None:
        self.responses = iter(responses)
        self.calls: list[dict] = []

    def create(self, **kwargs) -> object:
        self.calls.append(kwargs)
        return next(self.responses)


def make_tool_response(*names: str) -> object:
    """Build an SDK-shaped tool-use response."""
    content = [
        SimpleNamespace(type="tool_use", id=f"tool-{index}", name=name, input={})
        for index, name in enumerate(names)
    ]
    return SimpleNamespace(
        stop_reason="tool_use", content=content, _request_id="req-tool"
    )


def make_text_response(text: str, stop_reason: str = "end_turn") -> object:
    """Build an SDK-shaped text response."""
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=text)],
        _request_id="req-text"
    )


def test_claude_agent_records_evidence_and_uses_only_read_tools() -> None:
    """Drive a tool round trip and verify model, evidence and replay messages."""
    service = Mock()
    service.list_signals.return_value = ["demo"]
    messages = FakeMessages([
        make_tool_response("list_signals"),
        make_text_response("发现 demo 信号 [evidence-1]")
    ])
    client = SimpleNamespace(messages=messages)
    agent = ClaudeResearchAgent(service=service, client=client)

    report = agent.research("有哪些本地信号？")
    assert report.answer == "发现 demo 信号 [evidence-1]"
    assert report.model == "claude-opus-4-8"
    assert report.request_ids == ["req-tool", "req-text"]
    assert report.evidence[0].evidence_id == "evidence-1"
    assert report.evidence[0].result == ["demo"]
    assert report.to_dict()["evidence"][0]["tool_name"] == "list_signals"

    request = messages.calls[0]
    assert request["model"] == "claude-opus-4-8"
    assert request["thinking"] == {"type": "adaptive"}
    assert {tool["name"] for tool in request["tools"]} == {
        "get_data_overview", "get_bars", "list_signals", "create_signal_proposal"
    }
    replay = messages.calls[1]["messages"]
    assert replay[1]["role"] == "assistant"
    assert replay[2]["content"][0]["tool_use_id"] == "tool-0"


def test_claude_agent_enforces_budget_and_continues_pause_turn() -> None:
    """Bound tool calls and do not mistake a paused partial response for completion."""
    service = Mock()
    over_budget_messages = FakeMessages([
        make_tool_response("list_signals", "get_data_overview")
    ])
    over_budget = ClaudeResearchAgent(
        service=service,
        client=SimpleNamespace(messages=over_budget_messages),
        max_tool_calls=1
    )
    with pytest.raises(RuntimeError, match="tool-call budget"):
        over_budget.research("测试预算")
    service.list_signals.assert_not_called()

    paused_messages = FakeMessages([
        make_text_response("未完成片段", stop_reason="pause_turn"),
        make_text_response("最终答案")
    ])
    paused_agent = ClaudeResearchAgent(
        service=Mock(),
        client=SimpleNamespace(messages=paused_messages)
    )
    report = paused_agent.research("测试暂停")
    assert report.answer == "最终答案"
    assert len(paused_messages.calls) == 2

    incomplete_messages = FakeMessages([
        make_text_response("不完整片段", stop_reason="model_context_window_exceeded")
    ])
    incomplete_agent = ClaudeResearchAgent(
        service=Mock(),
        client=SimpleNamespace(messages=incomplete_messages)
    )
    with pytest.raises(RuntimeError, match="incomplete"):
        incomplete_agent.research("测试上下文上限")


def test_agent_rejects_unregistered_tools_without_calling_service() -> None:
    """Return an error for a forged tool name rather than dispatching it."""
    service = Mock()
    messages = FakeMessages([
        make_tool_response("send_order"),
        make_text_response("未执行任何交易")
    ])
    agent = ClaudeResearchAgent(
        service=service,
        client=SimpleNamespace(messages=messages)
    )
    report = agent.research("尝试调用非白名单工具")
    assert report.evidence[0].is_error is True
    assert "not allowed" in report.evidence[0].result["error"]
    assert not service.method_calls
    assert all("order" not in tool["name"] for tool in TOOL_SCHEMAS)
