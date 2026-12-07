"""Demo data helpers: the bundled sample notices.

``examples/sample_notices.txt`` is the single source of truth.  When the
package is imported from an installed wheel (where ``examples/`` is absent) a
short embedded sample keeps ``--demo`` working.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

__all__ = ["sample_path", "load_sample_text"]

_EMBEDDED_SAMPLE = """\
2026 국민 아이디어 공모전 - 생활 속 AI 활용
주최: 과학기술정보통신부
경품: 최우수상 100만원 상당 상품권, 우수상 30만원 상당 상품권 (총 20명 추첨)
마감: 2026-12-30
참여 조건: 대한민국 국민, 본인인증, 이메일 제출
https://example.go.kr/idea-2026
---
신세계 이마트 겨울 감사 페스티벌
주최: 이마트
경품: 50만원 상품권 (10명 추첨)
마감: 2026-12-20 마감
참여 조건: 앱 설치, 로그인, 인스타그램 팔로우 및 해시태그 게시
https://example.com/emart-winter
---
공공데이터 활용 서비스 경진대회 2026
주최: 행정안전부
경품: 대상 500만원, 최우수상 200만원 (총 5명 선정)
마감: 2027-01-15
참여 조건: 개인 또는 팀(3인 이하), 작동하는 서비스 제출, AI 자동 응모 금지
https://example.go.kr/data-contest
"""


def sample_path() -> Optional[Path]:
    """Locate ``examples/sample_notices.txt`` from the package location."""
    here = Path(__file__).resolve()
    for base in here.parents:
        candidate = base / "examples" / "sample_notices.txt"
        if candidate.is_file():
            return candidate
    return None


def load_sample_text() -> str:
    """Return the bundled sample notices as one text blob."""
    path = sample_path()
    if path is not None:
        return path.read_text(encoding="utf-8")
    return _EMBEDDED_SAMPLE
