import argparse
import json
from pathlib import Path
from typing import Any

from vnpy.research import ResearchDataService
from vnpy.research.agent import DEFAULT_MODEL, ClaudeResearchAgent


def _write_or_print(content: str, output: str | None) -> None:
    """Print a result or create a new file without overwriting an old review."""
    if output is None:
        print(content)
        return

    output_path = Path(output).expanduser()
    with output_path.open("x", encoding="utf-8") as file:
        file.write(content)
        file.write("\n")
    print(f"已保存：{output_path.resolve()}")


def _json(data: Any) -> str:
    """Serialize command output as readable JSON."""
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)


def build_parser() -> argparse.ArgumentParser:
    """Build the local research command line."""
    parser = argparse.ArgumentParser(description="vnpy 本机只读投研与策略提案")
    parser.add_argument("--lab-path", help="已有 AlphaLab 目录，信号位于其 signal 子目录")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("overview", help="列出本地数据库 K 线概况")
    commands.add_parser("signals", help="列出 AlphaLab 的 parquet 信号")

    proposal = commands.add_parser("proposal", help="生成不可执行的 top-k 等权草稿提案")
    proposal.add_argument("signal_name", help="信号名称或 .parquet 文件名")
    proposal.add_argument("--top-k", type=int, default=10)
    proposal.add_argument("--cash-ratio", type=float, default=0.95)
    proposal.add_argument("--min-signal", type=float)
    proposal.add_argument("--output", help="新建 JSON 文件；已有文件不会被覆盖")

    ask = commands.add_parser("ask", help="显式调用 Claude，基于本地只读工具生成投研报告")
    ask.add_argument("question", help="投研问题")
    ask.add_argument("--model", default=DEFAULT_MODEL)
    ask.add_argument("--max-turns", type=int, default=6)
    ask.add_argument("--max-tool-calls", type=int, default=12)
    ask.add_argument("--output", help="新建包含回答与工具证据的 JSON 文件")
    ask.add_argument(
        "--confirm-send",
        action="store_true",
        help="确认将问题及工具返回的本地数据发送到 Anthropic API"
    )
    return parser


def main() -> None:
    """Run offline research by default; never create a trading engine."""
    parser = build_parser()
    args = parser.parse_args()

    try:
        service = ResearchDataService(lab_path=args.lab_path)
        if args.command == "overview":
            _write_or_print(_json(service.get_bar_overview()), None)
        elif args.command == "signals":
            _write_or_print(_json(service.list_signals()), None)
        elif args.command == "proposal":
            proposal = service.create_signal_proposal(
                signal_name=args.signal_name,
                top_k=args.top_k,
                cash_ratio=args.cash_ratio,
                min_signal=args.min_signal
            )
            _write_or_print(proposal.to_json(), args.output)
        elif args.command == "ask":
            if not args.confirm_send:
                raise ValueError("ask 需要 --confirm-send；离线 proposal 不会发送任何数据")
            agent = ClaudeResearchAgent(
                service=service,
                model=args.model,
                max_turns=args.max_turns,
                max_tool_calls=args.max_tool_calls
            )
            report = agent.research(args.question)
            _write_or_print(report.to_json(), args.output)
    except Exception as exc:
        parser.exit(1, f"错误：{exc}\n")


if __name__ == "__main__":
    main()
