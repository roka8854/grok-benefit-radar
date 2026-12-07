"""Output formatting: JSON, Markdown and an aligned Korean-friendly table."""
from __future__ import annotations

import json
import unicodedata
from typing import Iterable, List, Sequence

from .models import BenefitNotice

__all__ = ["format_json", "format_markdown", "format_table", "yes_no", "disp_width"]


def disp_width(text: str) -> int:
    """Display width in terminal cells (East-Asian wide chars count as 2)."""
    width = 0
    for char in str(text):
        if unicodedata.combining(char):
            continue
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def _pad(text: str, width: int, align: str = "left") -> str:
    text = str(text)
    gap = max(0, width - disp_width(text))
    if align == "right":
        return " " * gap + text
    if align == "center":
        left = gap // 2
        return " " * left + text + " " * (gap - left)
    return text + " " * gap


def _truncate(text: str, width: int) -> str:
    text = str(text).replace("\n", " ")
    if disp_width(text) <= width:
        return text
    out = ""
    for char in text:
        if disp_width(out + char) > width - 1:
            break
        out += char
    return out + "…"


def yes_no(value: bool) -> str:
    return "필수" if value else "-"


def _rows(notices: Sequence[BenefitNotice]) -> List[List[str]]:
    rows: List[List[str]] = []
    for index, n in enumerate(notices, start=1):
        rows.append(
            [
                str(index),
                _truncate(n.title, 40),
                _truncate(n.organizer or "-", 16),
                _truncate(n.prize or "-", 26),
                f"{(n.prize_value_krw or 0):,}",
                "?" if n.winners is None else f"{n.winners:,}",
                n.deadline or "-",
                f"{n.days_left}일" if n.days_left is not None else "-",
                yes_no(n.requires_sns),
                yes_no(n.requires_login),
                "금지" if n.ai_auto_entry_forbidden else "-",
                f"{n.score:.1f}",
            ]
        )
    return rows


HEADERS = [
    "#", "제목", "주최", "경품", "가치(원)", "인원", "마감", "남은", "SNS", "로그인", "AI자동", "점수"
]
ALIGN = ["right", "left", "left", "left", "right", "right", "left", "right", "center", "center", "center", "right"]


def format_table(notices: Sequence[BenefitNotice], *, max_title: int = 40) -> str:
    """Human-readable aligned table for the terminal."""
    if not notices:
        return "(공고 없음)"
    rows = _rows(notices)
    widths = []
    for idx, header in enumerate(HEADERS):
        cell_widths = [disp_width(header)] + [disp_width(row[idx]) for row in rows]
        widths.append(max(cell_widths))

    def line(cells: Iterable[str], fill: str = " ") -> str:
        parts = [
            _pad(cell, widths[i], ALIGN[i]) for i, cell in enumerate(cells)
        ]
        return "│ " + " │ ".join(parts) + " │"

    sep_top = "┌" + "┬".join("─" * (w + 2) for w in widths) + "┐"
    sep_mid = "├" + "┼".join("─" * (w + 2) for w in widths) + "┤"
    sep_bot = "└" + "┴".join("─" * (w + 2) for w in widths) + "┘"
    out = [sep_top, line(HEADERS), sep_mid]
    out.extend(line(row) for row in rows)
    out.append(sep_bot)
    return "\n".join(out)


def format_markdown(notices: Sequence[BenefitNotice]) -> str:
    """GitHub-flavored Markdown table (used by the web UI and README)."""
    header = (
        "| # | 제목 | 주최 | 경품 | 가치(원) | 인원 | 마감 | 남은 | SNS | 로그인 | AI자동 | 점수 |\n"
        "|---:|---|---|---|---:|---:|---|---:|---|---|---|---:|"
    )
    if not notices:
        return header + "\n| - | (공고 없음) | | | | | | | | | | |"
    lines = [header]
    for row in _rows(notices):
        cells = [c.replace("|", "\\|") for c in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def format_json(result, *, indent: int = 2) -> str:
    """JSON output of a :class:`~grok_benefit_radar.engine.RadarResult`."""
    if hasattr(result, "to_dict"):
        payload = result.to_dict()
    else:
        payload = {"notices": [n.to_dict() for n in result]}
    return json.dumps(payload, ensure_ascii=False, indent=indent)
