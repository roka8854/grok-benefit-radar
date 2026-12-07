"""Offline (no-API) Korean notice parser.

The parser is a best-effort rule-based extractor.  It exists so that the tool
is useful with ``--demo`` or without an ``XAI_API_KEY`` at all, and so that a
Grok outage never leaves the user with nothing.  Grok gives noticeably better
results on messy text; this module is the safety net.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Iterable, List, Optional

from .models import BenefitNotice

__all__ = [
    "split_notices",
    "parse_notices",
    "parse_notice",
    "parse_first_date",
    "parse_date",
    "find_dates",
    "parse_krw",
]

# Lines made only of dashes / equals signs separate notices.
_SEPARATOR = re.compile(r"^\s*(?:-{3,}|={3,}|\*{3,}|#{3,})\s*$")
_FULLWIDTH_COLON = "："

_KRNUM = {"억": 100_000_000, "만": 10_000, "천": 1_000}

_DATE_FULL = re.compile(
    r"(20\d{2})\s*(?:[-./년])\s*(\d{1,2})\s*(?:[-./월])\s*(\d{1,2})\s*일?"
)
_DATE_MD = re.compile(r"(?<![\d:])(\d{1,2})\s*[/.]\s*(\d{1,2})(?![\d:])")
_DATE_KR_MD = re.compile(r"(?<![\d:])(\d{1,2})\s*월\s*(\d{1,2})\s*일")

_AMOUNT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(억|만|천)?\s*(?:원|KRW|₩)", re.IGNORECASE)


def _clean(line: str) -> str:
    return line.replace(_FULLWIDTH_COLON, ":").strip()


def _strip_bullet(line: str) -> str:
    return re.sub(r"^\s*(?:[-*•·▪◦]|\d{1,2}[.)])\s*", "", line)


def split_notices(text: str) -> List[str]:
    """Split a raw text dump into individual notice blocks.

    Blocks are separated by 3+ dashes/equals, or, if there is no separator at
    all, by two or more consecutive blank lines.
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: List[str] = []
    current: List[str] = []
    for line in lines:
        if _SEPARATOR.match(line):
            if current:
                blocks.append("\n".join(current).strip())
            current = []
            continue
        current.append(line)
    if current:
        blocks.append("\n".join(current).strip())

    if len(blocks) <= 1:
        # No explicit separator: fall back to blank-line paragraphs.
        blocks = [b.strip() for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    return [b for b in blocks if b]


def find_dates(text: str) -> List[_dt.date]:
    """Find every recognizable date in ``text``, in order of appearance."""
    found: List[tuple] = []
    for m in _DATE_FULL.finditer(text):
        y, mo, d = (int(g) for g in m.groups())
        found.append((m.start(), _safe_date(y, mo, d)))
    for m in _DATE_KR_MD.finditer(text):
        mo, d = (int(g) for g in m.groups())
        found.append((m.start(), _safe_date(_dt.date.today().year, mo, d)))
    for m in _DATE_MD.finditer(text):
        mo, d = (int(g) for g in m.groups())
        found.append((m.start(), _safe_date(_dt.date.today().year, mo, d)))
    found = [(pos, d) for pos, d in found if d is not None]
    found.sort(key=lambda item: item[0])
    # De-duplicate consecutive identical dates (overlapping regexes).
    result: List[_dt.date] = []
    for _, d in found:
        if not result or result[-1] != d:
            result.append(d)
    return result


def _safe_date(year: int, month: int, day: int) -> Optional[_dt.date]:
    try:
        return _dt.date(year, month, day)
    except ValueError:
        return None


def parse_date(text: str, *, today: Optional[_dt.date] = None) -> Optional[_dt.date]:
    """Parse the first date in ``text``; month/day-only dates get a year."""
    today = today or _dt.date.today()
    match = _DATE_FULL.search(text) or _DATE_KR_MD.search(text) or _DATE_MD.search(text)
    if not match:
        return None
    groups = match.groups()
    if len(groups) == 3:
        return _safe_date(int(groups[0]), int(groups[1]), int(groups[2]))
    month, day = int(groups[0]), int(groups[1])
    candidate = _safe_date(today.year, month, day)
    if candidate and candidate < today - _dt.timedelta(days=180):
        candidate = _safe_date(today.year + 1, month, day)
    return candidate


def parse_first_date(text: str) -> Optional[str]:
    """ISO string of the first date in ``text`` (empty string when none)."""
    date = parse_date(text)
    return date.isoformat() if date else None


def parse_krw(text: str) -> Optional[int]:
    """Extract the first Korean money amount as an integer won value.

    ``"10만원"`` -> ``100000``, ``"1,500,000원"`` -> ``1500000``.
    """
    if not text:
        return None
    best: Optional[int] = None
    for match in _AMOUNT.finditer(text):
        number, unit = match.group(1), match.group(2)
        value = float(number.replace(",", ""))
        if unit:
            value *= _KRNUM[unit]
        amount = int(round(value))
        if best is None or amount > best:
            best = amount
    return best


def _field(text: str, *labels: str) -> str:
    """Return the value of the first ``label: value`` line found."""
    for label in labels:
        pattern = re.compile(
            r"^\s*(?:[-*•·]\s*)?" + label + r"\s*(?:기관|일|기한|기간)?\s*:\s*(.+)$",
            re.MULTILINE,
        )
        match = pattern.search(text)
        if match:
            return match.group(1).strip()
        # Also accept "label value" written inline on one line with the title.
        inline = re.compile(r"(?:^|\s)" + label + r"\s*:\s*([^|\n]{2,80})")
        match = inline.search(text)
        if match:
            return match.group(1).strip()
    return ""


def _winners(text: str) -> Optional[int]:
    patterns = (
        r"(?:추첨|당첨|선정|증정)\D{0,12}?(\d[\d,]{0,6})\s*명",
        r"(\d[\d,]{0,6})\s*명\s*(?:추첨|에게|에\s*증정|선정)",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            try:
                value = int(match.group(1).replace(",", ""))
            except ValueError:
                continue
            if 0 < value <= 100_000:
                return value
    return None


def _conditions(text: str) -> List[str]:
    raw = _field(text, "참여\\s*조건", "응모\\s*조건", "신청\\s*조건", "자격\\s*요건")
    if not raw:
        return []
    parts = re.split(r"[,·/]| 및 | 그리고 |\s{2,}", raw)
    cleaned: List[str] = []
    for part in parts:
        value = _strip_bullet(part).strip(" .。")
        if value and value not in cleaned:
            cleaned.append(value)
    return cleaned[:8]


def _first_url(text: str) -> str:
    match = re.search(r"https?://[^\s<>()\"']+", text)
    return match.group(0).rstrip(".,)") if match else ""


def _has_any(text: str, needles: Iterable[str]) -> bool:
    return any(needle in text for needle in needles)


def parse_notice(block: str, *, today: Optional[_dt.date] = None) -> Optional[BenefitNotice]:
    """Parse one notice block into a :class:`BenefitNotice`."""
    lines = [ln for ln in (_clean(line) for line in block.split("\n")) if ln]
    if not lines:
        return None

    title_line = lines[0]
    title_match = re.match(r"^\s*(?:제목|공고명|이벤트명)\s*:\s*(.+)$", title_line)
    title = (title_match.group(1) if title_match else title_line).lstrip("#").strip()
    body = "\n".join(lines[1:]) if len(lines) > 1 else ""
    full = f"{title}\n{body}"

    organizer = _field(full, "주최", "주관", "기관")
    prize = _field(full, "경품", "상품", "상품권", "상금", "혜택")
    if not prize:
        match = re.search(r"(?:경품|상품|상금|혜택)\s*(?:으로|로)?\s*([^\n]{2,60})", full)
        prize = match.group(1).strip() if match else ""

    deadline_text = _field(full, "마감", "접수\\s*기간", "응모\\s*기간", "신청\\s*기간", "마감일")
    deadline: Optional[_dt.date] = parse_date(deadline_text) if deadline_text else None
    if deadline is None:
        dates = find_dates(body or full)
        deadline = max(dates) if dates else None

    requires_sns = _has_any(
        full,
        ("팔로우", "리포스트", "리트윗", "RT", "인스타그램", "인스타", "해시태그",
         "태그", "좋아요", "구독", "공유", "릴스", "스토리"),
    )
    requires_login = _has_any(
        full, ("로그인", "회원가입", "본인인증", "앱 설치", "앱 다운로드", "앱에서")
    )
    ai_forbidden = _has_any(
        full, ("AI 자동", "자동 응모", "자동응모", "매크로", "봇", "자동화 프로그램")
    )

    notice = BenefitNotice(
        title=title or "(제목 없음)",
        organizer=organizer,
        prize=prize,
        prize_value_krw=parse_krw(prize) or parse_krw(full),
        winners=_winners(body or full),
        deadline=deadline.isoformat() if deadline else None,
        conditions=_conditions(full),
        requires_sns=requires_sns,
        requires_login=requires_login,
        ai_auto_entry_forbidden=ai_forbidden,
        url=_first_url(full),
        source="heuristic",
        raw_text=block.strip(),
    )
    return notice


def parse_notices(text: str, *, today: Optional[_dt.date] = None) -> List[BenefitNotice]:
    """Parse every notice block in ``text``."""
    notices: List[BenefitNotice] = []
    for block in split_notices(text):
        notice = parse_notice(block, today=today)
        if notice is not None:
            notices.append(notice)
    return notices
