"""Analysis pipeline: text -> notices -> scores.

Keeps the Grok / offline decision in one place so the CLI and the web UI
behave identically, including the graceful fallback when the API is missing or
failing.
"""
from __future__ import annotations

import datetime as _dt
import os
from dataclasses import dataclass, field
from typing import List, Optional

from . import parser as _parser
from .demo import load_sample_text
from .grok_client import GrokClient, GrokError
from .models import BenefitNotice
from .scoring import score_notices

__all__ = ["RadarResult", "analyze", "demo_text"]


@dataclass
class RadarResult:
    """Everything one run produced, including what went wrong and why."""

    notices: List[BenefitNotice] = field(default_factory=list)
    mode: str = "heuristic"  # "grok" | "heuristic"
    model: Optional[str] = None
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "model": self.model,
            "count": len(self.notices),
            "warnings": list(self.warnings),
            "notices": [n.to_dict() for n in self.notices],
        }


def demo_text() -> str:
    """Bundled sample notices."""
    return load_sample_text()


def analyze(
    text: str,
    *,
    demo: bool = False,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    client: Optional[GrokClient] = None,
    offline: bool = False,
    today: Optional[_dt.date] = None,
) -> RadarResult:
    """Extract and score notices from ``text``.

    Args:
        text: raw Korean notices.  Ignored when ``demo`` is true.
        demo: analyze the bundled sample instead of ``text``.
        model: Grok model name (defaults to the client's default).
        api_key: overrides ``XAI_API_KEY``.
        client: injected :class:`GrokClient` (mainly for tests).
        offline: never call the API even if a key exists.
        today: reference date for deadline math (tests pin this).
    """
    warnings: List[str] = []
    if demo:
        text = demo_text()

    text = (text or "").strip()
    if not text:
        return RadarResult(notices=[], warnings=["분석할 텍스트가 비어 있습니다."])

    notices: List[BenefitNotice] = []
    mode = "heuristic"
    used_model: Optional[str] = None

    key_present = bool(api_key or os.environ.get("XAI_API_KEY") or client)
    if not offline and key_present:
        try:
            grok = client or GrokClient(api_key=api_key, model=model or "grok-4")
            if model:
                grok.model = model
            notices = grok.extract(text)
            mode = "grok"
            used_model = grok.model
        except GrokError as exc:
            warnings.append(f"Grok 호출 실패 → 규칙 기반 파서로 대체했습니다: {exc}")
            notices = []
    elif not offline:
        warnings.append(
            "XAI_API_KEY 가 없어 규칙 기반 파서로 분석했습니다. "
            "실제 Grok 분석은 XAI_API_KEY 설정 후 사용하세요."
        )
    else:
        warnings.append("오프라인 모드: 규칙 기반 파서로 분석했습니다.")

    if not notices:
        notices = _parser.parse_notices(text, today=today)
        if mode == "grok":
            mode = "heuristic"

    notices = score_notices(notices, today=today)
    if not notices:
        warnings.append("공고를 하나도 찾지 못했습니다. 구분선(---)으로 공고를 나눠 보세요.")
    return RadarResult(notices=notices, mode=mode, model=used_model, warnings=warnings)
