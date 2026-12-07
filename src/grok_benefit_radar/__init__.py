"""Grok Benefit Radar — 한국어 공고·경품·혜택을 Grok 으로 정리하는 CLI + 웹 UI."""

from .engine import RadarResult, analyze
from .models import BenefitNotice
from .scoring import score_notice, score_notices

__version__ = "0.1.0"

__all__ = [
    "RadarResult",
    "BenefitNotice",
    "analyze",
    "score_notice",
    "score_notices",
    "__version__",
]
