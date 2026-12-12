import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from .service import ResearchDataService


DEFAULT_MODEL = "claude-opus-4-8"

SYSTEM_PROMPT = """
你是 vnpy 的只读量化投研助手。你只能使用提供的本地数据工具，不得声称已连接交易账户、已下单或已获批。
区分数据事实、计算结果和主观推断，不得编造缺失行情、财务数据、新闻或业绩。
调用工具后，用结果中的 evidence_id 为关键事实标注来源，格式为 [evidence-N]。
策略提案永远是草稿，不是收益承诺或交易指令；说明数据日期、样本范围、费用和过拟合等局限。
如果本地数据不足，明确指出缺口，不要根据常识补齐数值。使用中文回答。
""".strip()

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "get_data_overview",
        "description": "查询本地 vnpy 数据库已有哪些 K 线及其时间范围。研究数据是否足够时先调用。",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False
        }
    },
    {
        "name": "get_bars",
        "description": "读取指定合约的本地历史 K 线。需要分析实际价格时调用；不会获取实时行情。",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "vt_symbol": {"type": "string", "description": "例如 600000.SSE"},
                "interval": {"type": "string", "enum": ["1m", "1h", "d", "w"]},
                "start": {"type": "string", "description": "ISO 8601 开始时间"},
                "end": {"type": "string", "description": "ISO 8601 结束时间"},
                "limit": {"type": "integer", "description": "最多返回多少根，范围 1-1000"}
            },
            "required": ["vt_symbol", "interval", "start", "end"],
            "additionalProperties": False
        }
    },
    {
        "name": "list_signals",
        "description": "列出 AlphaLab 中可读取的 parquet 信号；不加载 pickle 模型或数据集。",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False
        }
    },
    {
        "name": "create_signal_proposal",
        "description": "根据最新一期信号生成 top-k 等权草稿提案。仅计算目标权重，不创建或发送订单。",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "signal_name": {"type": "string", "description": "list_signals 返回的名称"},
                "top_k": {"type": "integer", "description": "正整数持仓数量上限"},
                "cash_ratio": {"type": "number", "description": "目标资金比例，范围 (0, 1]"},
                "min_signal": {"type": "number", "description": "可选的最低信号值"}
            },
            "required": ["signal_name"],
            "additionalProperties": False
        }
    }
]


@dataclass(frozen=True)
class ToolEvidence:
    """Auditable input and output of one read-only tool call."""

    evidence_id: str
    tool_name: str
    arguments: dict[str, Any]
    result: Any
    is_error: bool = False


@dataclass(frozen=True)
class ResearchReport:
    """AI narrative plus the exact local evidence used to produce it."""

    question: str
    answer: str
    model: str
    created_at: str
    evidence: list[ToolEvidence]
    request_ids: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Convert the report to a JSON-serializable dictionary."""
        return asdict(self)

    def to_json(self) -> str:
        """Serialize the report without storing hidden reasoning."""
        return json.dumps(
            self.to_dict(),
            ensure_ascii=False,
            indent=2,
            sort_keys=True
        )


class ClaudeResearchAgent:
    """Run a bounded Claude tool loop with no trading tools in its registry."""

    def __init__(
        self,
        service: ResearchDataService,
        client: Any | None = None,
        model: str = DEFAULT_MODEL,
        max_turns: int = 6,
        max_tool_calls: int = 12
    ) -> None:
        """Create the agent lazily so offline research needs no AI SDK."""
        if max_turns <= 0 or max_tool_calls <= 0:
            raise ValueError("max_turns and max_tool_calls must be positive")
        if client is None:
            try:
                from anthropic import Anthropic
            except ImportError as exc:
                raise RuntimeError(
                    "AI research requires the optional anthropic package: pip install anthropic"
                ) from exc
            client = Anthropic()

        self.service = service
        self.client: Any = client
        self.model = model
        self.max_turns = max_turns
        self.max_tool_calls = max_tool_calls

    def research(self, question: str) -> ResearchReport:
        """Answer from local evidence with explicit turn and tool budgets."""
        if not question.strip():
            raise ValueError("question must not be empty")

        messages: list[dict[str, Any]] = [{"role": "user", "content": question}]
        evidence: list[ToolEvidence] = []
        request_ids: list[str] = []

        for _ in range(self.max_turns):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                tools=TOOL_SCHEMAS,
                messages=messages,
                thinking={"type": "adaptive"},
                output_config={"effort": "high"}
            )
            request_id = getattr(response, "_request_id", None)
            if request_id:
                request_ids.append(request_id)

            if response.stop_reason == "refusal":
                raise RuntimeError("Claude declined this research request")
            if response.stop_reason == "max_tokens":
                raise RuntimeError("Claude response reached max_tokens")

            messages.append({"role": "assistant", "content": response.content})
            tool_uses = [block for block in response.content if block.type == "tool_use"]
            if not tool_uses:
                if response.stop_reason == "pause_turn":
                    continue
                if response.stop_reason not in {"end_turn", "stop_sequence"}:
                    raise RuntimeError(f"Claude response was incomplete: {response.stop_reason}")
                answer = "\n".join(
                    block.text for block in response.content if block.type == "text"
                ).strip()
                if answer:
                    return ResearchReport(
                        question=question,
                        answer=answer,
                        model=self.model,
                        created_at=datetime.now(timezone.utc).isoformat(),
                        evidence=evidence,
                        request_ids=request_ids
                    )
                raise RuntimeError(f"Claude returned no answer: {response.stop_reason}")

            if len(evidence) + len(tool_uses) > self.max_tool_calls:
                raise RuntimeError("Research tool-call budget exhausted")

            tool_results: list[dict[str, Any]] = []
            for block in tool_uses:
                evidence_id = f"evidence-{len(evidence) + 1}"
                arguments = dict(block.input)
                is_error = False
                try:
                    result = self._execute_tool(block.name, arguments)
                except (FileNotFoundError, KeyError, TypeError, ValueError) as exc:
                    result = {"error": str(exc)}
                    is_error = True

                evidence.append(ToolEvidence(
                    evidence_id=evidence_id,
                    tool_name=block.name,
                    arguments=arguments,
                    result=result,
                    is_error=is_error
                ))
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": json.dumps(
                        {"evidence_id": evidence_id, "data": result},
                        ensure_ascii=False,
                        default=str
                    ),
                    "is_error": is_error
                })
            messages.append({"role": "user", "content": tool_results})

        raise RuntimeError("Research turn budget exhausted")

    def _execute_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        """Dispatch only the fixed read-only allowlist."""
        if name == "get_data_overview":
            return self.service.get_bar_overview()
        if name == "get_bars":
            return self.service.get_bars(**arguments)
        if name == "list_signals":
            return self.service.list_signals()
        if name == "create_signal_proposal":
            proposal = self.service.create_signal_proposal(**arguments)
            return proposal.to_dict()
        raise ValueError(f"Tool is not allowed: {name}")
