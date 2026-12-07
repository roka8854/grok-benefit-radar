"""Data models for Grok Benefit Radar.

Every notice, whether extracted by Grok or by the offline heuristic parser,
is normalized into :class:`BenefitNotice` so that the CLI, the scorer and the
web UI all speak the same language.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

__all__ = ["BenefitNotice", "NOTICE_FIELDS"]

#: The public JSON keys of a notice, in display order.
NOTICE_FIELDS = (
    "title",
    "organizer",
    "prize",
    "prize_value_krw",
    "winners",
    "deadline",
    "days_left",
    "expired",
    "conditions",
    "requires_sns",
    "requires_login",
    "ai_auto_entry_forbidden",
    "url",
    "score",
    "score_breakdown",
    "source",
    "raw_text",
)


def _as_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).replace(",", "").replace("원", "").strip()))
    except (TypeError, ValueError):
        return None


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "예", "필수", "o"}


def _as_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts = [p.strip() for p in value.replace("·", ",").split(",")]
        return [p for p in parts if p]
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [str(value).strip()]


@dataclass
class BenefitNotice:
    """A single Korean give-away / event notice, normalized for comparison."""

    title: str
    organizer: str = ""
    prize: str = ""
    prize_value_krw: Optional[int] = None
    winners: Optional[int] = None
    deadline: Optional[str] = None  # ISO-8601 date, e.g. "2026-12-31"
    conditions: List[str] = field(default_factory=list)
    requires_sns: bool = False
    requires_login: bool = False
    ai_auto_entry_forbidden: bool = False
    url: str = ""
    days_left: Optional[int] = None
    expired: bool = False
    score: float = 0.0
    score_breakdown: Dict[str, Any] = field(default_factory=dict)
    source: str = "heuristic"
    raw_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable dict with the public keys only."""
        data = asdict(self)
        return {key: data[key] for key in NOTICE_FIELDS}

    @classmethod
    def from_dict(cls, data: Dict[str, Any], *, source: str = "grok") -> "BenefitNotice":
        """Build a notice from loose model output (missing keys, wrong types)."""
        title = str(data.get("title") or "").strip() or "(제목 없음)"
        deadline = data.get("deadline")
        if deadline in ("", "null", "None", "-"):
            deadline = None
        notice = cls(
            title=title,
            organizer=str(data.get("organizer") or "").strip(),
            prize=str(data.get("prize") or "").strip(),
            prize_value_krw=_as_int(data.get("prize_value_krw")),
            winners=_as_int(data.get("winners")),
            deadline=str(deadline)[:10] if deadline else None,
            conditions=_as_list(data.get("conditions")),
            requires_sns=_as_bool(data.get("requires_sns")),
            requires_login=_as_bool(data.get("requires_login")),
            ai_auto_entry_forbidden=_as_bool(data.get("ai_auto_entry_forbidden")),
            url=str(data.get("url") or "").strip(),
            source=source,
            raw_text=str(data.get("raw_text") or ""),
        )
        if notice.winners is not None and notice.winners <= 0:
            notice.winners = None
        return notice
