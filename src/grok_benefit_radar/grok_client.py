"""Minimal xAI Grok chat-completions client (standard library first).

Endpoint: ``https://api.x.ai/v1/chat/completions``
Models:   ``grok-4`` (default), ``grok-3``, ``grok-3-mini`` ...

Only ``urllib`` from the standard library is required.  If ``httpx`` is
installed it is used instead (keeps connections alive), and ``openai`` can be
used through its OpenAI-compatible base_url — see the README.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from .models import BenefitNotice

__all__ = [
    "GrokError",
    "GrokClient",
    "DEFAULT_MODEL",
    "DEFAULT_BASE_URL",
    "parse_model_json",
    "EXTRACTION_SCHEMA",
]

DEFAULT_MODEL = "grok-4"
DEFAULT_BASE_URL = "https://api.x.ai/v1"
MAX_CHARS_PER_REQUEST = 9_000

EXTRACTION_SCHEMA: Dict[str, Any] = {
    "title": "string — 공고 제목",
    "organizer": "string — 주최 기관/기업명 (모르면 빈 문자열)",
    "prize": "string — 경품/혜택 요약",
    "prize_value_krw": "integer — 1인 기준 경품의 원화 환산 가치 (추정 가능, 모르면 null)",
    "winners": "integer — 당첨/선정 인원 (모르면 null)",
    "deadline": "string — 마감일 YYYY-MM-DD (모르면 null)",
    "conditions": ["string — 참여 조건 목록"],
    "requires_sns": "boolean — 팔로우/리포스트/해시태그 등 SNS 활동 필수 여부",
    "requires_login": "boolean — 회원가입/로그인/앱 설치/본인인증 필수 여부",
    "ai_auto_entry_forbidden": "boolean — AI·매크로 자동 응모 금지 문구 여부",
    "url": "string — 공고 URL (없으면 빈 문자열)",
}

SYSTEM_PROMPT = (
    "당신은 한국어 이벤트·공고·혜택 공지문을 구조화하는 데이터 추출기입니다. "
    "주어진 텍스트에 실제로 적힌 내용만 사용하고, 추측으로 값을 만들지 마세요. "
    "확실하지 않은 값은 null 로 두세요. 반드시 JSON 만 출력합니다."
)

USER_PROMPT_TEMPLATE = """다음 텍스트에는 여러 개의 이벤트/공고가 들어 있을 수 있습니다.
각 공고를 아래 JSON 스키마에 맞춰 하나의 객체로 추출하고,
최상위를 {{"notices": [ ... ]}} 형태의 JSON 으로만 답하세요. 설명 문장은 쓰지 마세요.

스키마 (각 항목의 의미):
{schema}

규칙:
- deadline 은 YYYY-MM-DD 형식. 연도가 없으면 텍스트 안의 연도를 쓰고, 없으면 null.
- prize_value_krw 는 '10만원 상품권' -> 100000 처럼 숫자로. 1인당 가치 기준.
- 마감이 지난 공고도 빠짐없이 포함하세요.
- SNS 필수 / 로그인 필수 / AI 자동응모 금지 문구는 텍스트에 근거가 있을 때만 true.

텍스트:
\"\"\"
{text}
\"\"\"
"""

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


class GrokError(RuntimeError):
    """Raised when the Grok API cannot be reached or returns unusable output."""


def parse_model_json(raw: str) -> List[Dict[str, Any]]:
    """Parse model output into a list of notice dicts, tolerating code fences."""
    text = _FENCE.sub("", raw.strip())
    # Grab the outermost JSON object if the model wrapped it in prose.
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise GrokError("Grok 응답에서 JSON 을 찾지 못했습니다.")
    try:
        payload = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise GrokError(f"Grok 응답 JSON 파싱 실패: {exc}") from exc

    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("notices", "results", "items", "data"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        if "title" in payload:
            return [payload]
    raise GrokError("Grok 응답 JSON 구조를 해석할 수 없습니다.")


def _default_transport(
    url: str, headers: Dict[str, str], payload: Dict[str, Any], timeout: float
) -> Dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise GrokError(f"xAI API HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise GrokError(f"xAI API 연결 실패: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise GrokError(f"xAI API 응답 파싱 실패: {exc}") from exc


def _httpx_transport(
    base_url: str, api_key: str, timeout: float
) -> Callable[[str, Dict[str, str], Dict[str, Any], float], Dict[str, Any]]:
    try:
        import httpx  # type: ignore
    except ImportError:  # pragma: no cover - httpx is optional
        return _default_transport

    client = httpx.Client(base_url=base_url, timeout=timeout)

    def transport(url: str, headers: Dict[str, str], payload: Dict[str, Any], t: float):
        try:
            response = client.post("/chat/completions", json=payload, headers=headers)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:  # pragma: no cover
            raise GrokError(
                f"xAI API HTTP {exc.response.status_code}: {exc.response.text[:500]}"
            ) from exc
        except httpx.HTTPError as exc:  # pragma: no cover
            raise GrokError(f"xAI API 연결 실패: {exc}") from exc

    return transport


def _chunks(text: str, limit: int = MAX_CHARS_PER_REQUEST) -> List[str]:
    if len(text) <= limit:
        return [text]
    chunks: List[str] = []
    current: List[str] = []
    size = 0
    for block in re.split(r"(?m)^\s*(?:-{3,}|={3,})\s*$", text):
        if size + len(block) > limit and current:
            chunks.append("\n---\n".join(current))
            current, size = [], 0
        current.append(block)
        size += len(block) + 5
    if current:
        chunks.append("\n---\n".join(current))
    return chunks


class GrokClient:
    """Thin wrapper around xAI's OpenAI-compatible chat-completions API."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        model: str = DEFAULT_MODEL,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 60.0,
        transport: Optional[
            Callable[[str, Dict[str, str], Dict[str, Any], float], Dict[str, Any]]
        ] = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("XAI_API_KEY", "")
        if not self.api_key:
            raise GrokError(
                "XAI_API_KEY 가 없습니다. 환경변수로 키를 넣거나 --demo 로 실행하세요."
            )
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._transport = transport
        self._http_client_url = f"{self.base_url}/chat/completions"

    # -- low level ---------------------------------------------------------
    def _transport_fn(self):
        if self._transport is not None:
            return self._transport
        if os.environ.get("GROK_RADAR_HTTP") == "httpx":  # pragma: no cover
            return _httpx_transport(self.base_url, self.api_key, self.timeout)
        return _default_transport

    def complete(self, prompt: str, *, system: str = SYSTEM_PROMPT) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "stream": False,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        data = self._transport_fn()(self._http_client_url, headers, payload, self.timeout)
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise GrokError(f"xAI API 응답 형식이 예상과 다릅니다: {exc}") from exc

    # -- high level --------------------------------------------------------
    def extract(self, text: str, *, model: Optional[str] = None) -> List[BenefitNotice]:
        """Extract notices from raw text. Long input is chunked and merged."""
        if model:
            self.model = model
        schema_text = json.dumps(EXTRACTION_SCHEMA, ensure_ascii=False, indent=2)
        notices: List[BenefitNotice] = []
        for chunk in _chunks(text):
            prompt = USER_PROMPT_TEMPLATE.format(schema=schema_text, text=chunk)
            raw = self.complete(prompt)
            for item in parse_model_json(raw):
                notice = BenefitNotice.from_dict(item, source=f"grok:{self.model}")
                if not notice.raw_text:
                    notice.raw_text = chunk.strip()[:2000]
                notices.append(notice)
        return notices
