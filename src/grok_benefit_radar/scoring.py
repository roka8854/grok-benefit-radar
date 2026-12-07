"""Value-for-effort scoring ("가성비 점수").

The score answers one question: *how much is one person likely to get, for how
much work?*  It is deliberately simple and fully explained in the breakdown so
the number can be argued with rather than trusted blindly.

Formula
-------
::

    per_winner = prize_value_krw / max(winners, 1)
    value_part = 100 * log10(per_winner + 1) / log10(MAX_VALUE + 1)      (capped)
    effort_multiplier = 1 - (0.08*SNS + 0.05*login + 0.02*extra conditions)
                          clipped to [0.5, 1.0]
    score = round(value_part * effort_multiplier, 1)

An expired notice always scores ``0.0`` — no matter how big the prize, a closed
deadline is worth nothing today.
"""
from __future__ import annotations

import datetime as _dt
import math
from typing import Any, Dict, Optional

from .models import BenefitNotice

__all__ = ["MAX_VALUE_KRW", "score_notice", "score_notices", "score_all"]

#: A per-winner prize at (or above) this value saturates the value component.
MAX_VALUE_KRW = 1_000_000

SNS_PENALTY = 0.08
LOGIN_PENALTY = 0.05
CONDITION_PENALTY = 0.02
MAX_CONDITION_PENALTY = 0.10
MIN_MULTIPLIER = 0.5


def _days_left(deadline: Optional[str], today: _dt.date) -> Optional[int]:
    if not deadline:
        return None
    try:
        end = _dt.date.fromisoformat(deadline[:10])
    except ValueError:
        return None
    return (end - today).days


def score_notice(notice: BenefitNotice, *, today: Optional[_dt.date] = None) -> BenefitNotice:
    """Fill ``score``, ``score_breakdown``, ``days_left`` and ``expired`` in place."""
    today = today or _dt.date.today()
    days_left = _days_left(notice.deadline, today)
    notice.days_left = days_left
    notice.expired = bool(days_left is not None and days_left < 0)

    winners = notice.winners if notice.winners and notice.winners > 0 else 1
    value = notice.prize_value_krw or 0
    per_winner = value / winners

    if per_winner > 0:
        value_part = (
            math.log10(per_winner + 1) / math.log10(MAX_VALUE_KRW + 1) * 100.0
        )
        value_part = min(100.0, value_part)
    else:
        value_part = 0.0

    penalty = 0.0
    if notice.requires_sns:
        penalty += SNS_PENALTY
    if notice.requires_login:
        penalty += LOGIN_PENALTY
    extra = max(0, len(notice.conditions) - 1) * CONDITION_PENALTY
    penalty += min(MAX_CONDITION_PENALTY, extra)
    multiplier = max(MIN_MULTIPLIER, 1.0 - penalty)

    score = round(value_part * multiplier, 1)
    if notice.expired:
        score = 0.0

    notice.score = score
    notice.score_breakdown = {
        "per_winner_krw": int(round(per_winner)),
        "value_part": round(value_part, 1),
        "effort_multiplier": round(multiplier, 3),
        "penalty": round(penalty, 3),
        "days_left": days_left,
        "expired": notice.expired,
    }
    return notice


def score_notices(
    notices: list, *, today: Optional[_dt.date] = None
) -> list:
    """Score a list of notices and return them sorted by score (desc)."""
    today = today or _dt.date.today()
    for notice in notices:
        score_notice(notice, today=today)
    return sorted(notices, key=lambda n: (-n.score, n.days_left if n.days_left is not None else 9999))


def score_all(notices: list, *, today: Optional[_dt.date] = None) -> list:
    """Alias of :func:`score_notices` kept for readability in the CLI."""
    return score_notices(notices, today=today)
