import hashlib
import json
import math
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from typing import Any


@dataclass(frozen=True)
class TargetPosition:
    """A non-executable target weight derived from a signal."""

    vt_symbol: str
    signal: float
    target_weight: float


@dataclass(frozen=True)
class StrategyProposal:
    """An immutable research proposal, never an order or approval token."""

    proposal_id: str
    created_at: str
    status: str
    executable: bool
    signal_name: str
    signal_sha256: str
    as_of: str
    top_k: int
    min_signal: float | None
    cash_ratio: float
    targets: list[TargetPosition]
    warnings: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Convert the proposal to a JSON-serializable dictionary."""
        return asdict(self)

    def to_json(self) -> str:
        """Serialize the proposal deterministically for storage or review."""
        return json.dumps(
            self.to_dict(),
            ensure_ascii=False,
            indent=2,
            sort_keys=True
        )


def _parse_datetime(value: object) -> datetime:
    """Parse a signal timestamp and normalize aware values to naive UTC."""
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, datetime.min.time())
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise ValueError(f"Invalid signal datetime: {value!r}")

    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _hash_rows(rows: list[dict[str, Any]]) -> str:
    """Provide a content hash when the caller has no source-file hash."""
    serialized = json.dumps(
        rows,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def create_top_k_proposal(
    signal_name: str,
    rows: list[dict[str, Any]],
    top_k: int = 10,
    cash_ratio: float = 0.95,
    min_signal: float | None = None,
    signal_sha256: str | None = None,
    created_at: datetime | None = None
) -> StrategyProposal:
    """Select latest finite signals and build an equal-weight draft proposal."""
    if not signal_name.strip():
        raise ValueError("Signal name must not be empty")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
        raise ValueError("top_k must be a positive integer")
    if not math.isfinite(cash_ratio) or not 0 < cash_ratio <= 1:
        raise ValueError("cash_ratio must be in (0, 1]")
    if min_signal is not None and not math.isfinite(min_signal):
        raise ValueError("min_signal must be finite")
    if not rows:
        raise ValueError("Signal data is empty")

    timestamped_rows: list[tuple[datetime, dict[str, Any]]] = []
    for index, row in enumerate(rows):
        if "datetime" not in row or "vt_symbol" not in row or "signal" not in row:
            raise ValueError("Signal rows require datetime, vt_symbol and signal")
        try:
            timestamp = _parse_datetime(row["datetime"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid datetime at signal row {index}") from exc
        timestamped_rows.append((timestamp, row))

    latest = max(timestamp for timestamp, _ in timestamped_rows)
    latest_rows = [row for timestamp, row in timestamped_rows if timestamp == latest]

    candidates: list[tuple[str, float]] = []
    seen_symbols: set[str] = set()
    invalid_count = 0
    for row in latest_rows:
        vt_symbol = str(row["vt_symbol"]).strip()
        if not vt_symbol:
            raise ValueError("Latest signal contains an empty vt_symbol")
        if vt_symbol in seen_symbols:
            raise ValueError(f"Duplicate latest signal for {vt_symbol}")
        seen_symbols.add(vt_symbol)

        try:
            signal = float(row["signal"])
        except (TypeError, ValueError):
            invalid_count += 1
            continue
        if not math.isfinite(signal):
            invalid_count += 1
            continue
        if min_signal is not None and signal < min_signal:
            continue
        candidates.append((vt_symbol, signal))

    if not candidates:
        raise ValueError("No valid signals at the latest timestamp")

    candidates.sort(key=lambda item: (-item[1], item[0]))
    selected = candidates[:top_k]
    target_weight = cash_ratio / len(selected)
    targets = [
        TargetPosition(vt_symbol, signal, target_weight)
        for vt_symbol, signal in selected
    ]

    as_of = latest.isoformat()
    source_hash = signal_sha256 or _hash_rows(rows)
    identity = {
        "signal_name": signal_name,
        "signal_sha256": source_hash,
        "as_of": as_of,
        "top_k": top_k,
        "min_signal": min_signal,
        "cash_ratio": cash_ratio,
        "targets": [asdict(target) for target in targets]
    }
    identity_json = json.dumps(
        identity,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":")
    )
    proposal_id = hashlib.sha256(identity_json.encode("utf-8")).hexdigest()

    timestamp = created_at or datetime.now(timezone.utc)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)

    warnings = [
        "Research only: this proposal is not an order and cannot be executed.",
        "Target weights are not adjusted for lots, fees, limits or available cash."
    ]
    if invalid_count:
        warnings.append(f"Ignored {invalid_count} non-finite latest signals.")

    return StrategyProposal(
        proposal_id=proposal_id,
        created_at=timestamp.isoformat(),
        status="draft",
        executable=False,
        signal_name=signal_name,
        signal_sha256=source_hash,
        as_of=as_of,
        top_k=top_k,
        min_signal=min_signal,
        cash_ratio=cash_ratio,
        targets=targets,
        warnings=warnings
    )
