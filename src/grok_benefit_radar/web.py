"""Dependency-free local web UI (``python -m grok_benefit_radar --serve``).

A single page: paste notices, press 분석, get a ranked table.  Built on
``http.server`` so nothing has to be installed.
"""
from __future__ import annotations

import html
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional
from urllib.parse import parse_qs

from .demo import load_sample_text
from .engine import RadarResult, analyze
from .render import format_table

__all__ = ["serve", "render_page", "render_result"]

_CSS = """
:root { color-scheme: light dark; }
* { box-sizing: border-box; }
body { margin: 0; font-family: -apple-system, "Apple SD Gothic Neo", "Segoe UI", sans-serif;
       background: #0f1115; color: #e8eaf0; line-height: 1.55; }
main { max-width: 1080px; margin: 0 auto; padding: 32px 20px 64px; }
h1 { font-size: 1.6rem; margin: 0 0 4px; }
h1 span { color: #6ea8fe; }
p.lead { color: #9aa4b6; margin: 0 0 24px; }
form { background: #171a21; border: 1px solid #262b36; border-radius: 12px; padding: 18px; }
textarea { width: 100%; min-height: 190px; resize: vertical; background: #0f1115; color: #e8eaf0;
           border: 1px solid #2c3240; border-radius: 8px; padding: 12px; font-family: ui-monospace, monospace;
           font-size: .86rem; }
.row { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-top: 12px; }
label { font-size: .85rem; color: #9aa4b6; }
select, button { font: inherit; border-radius: 8px; border: 1px solid #2c3240; background: #1f242e;
                 color: #e8eaf0; padding: 8px 12px; }
button.primary { background: #2f6fed; border-color: #2f6fed; color: #fff; font-weight: 600; cursor: pointer; }
button.primary:hover { background: #3d7bfa; }
button.ghost { cursor: pointer; }
table { width: 100%; border-collapse: collapse; margin-top: 22px; font-size: .86rem; }
th, td { padding: 8px 10px; border-bottom: 1px solid #262b36; text-align: left; vertical-align: top; }
th { color: #9aa4b6; font-weight: 600; white-space: nowrap; }
td.num, th.num { text-align: right; white-space: nowrap; }
tr:hover td { background: #161a22; }
.score { font-weight: 700; color: #6ee7a8; }
.score.zero { color: #8b93a3; }
.badge { display: inline-block; font-size: .72rem; padding: 1px 7px; border-radius: 999px;
         background: #232a36; color: #b7c0d1; margin-right: 4px; }
.badge.warn { background: #3a2626; color: #ff9e9e; }
.note { margin-top: 16px; font-size: .82rem; color: #9aa4b6; }
.legend { font-size: .78rem; color: #7b8494; margin-top: 8px; }
footer { margin-top: 40px; font-size: .78rem; color: #6c7484; }
"""


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _rows_html(result: RadarResult) -> str:
    rows = []
    for n in result.notices:
        score_class = "score" if n.score > 0 else "score zero"
        badges = []
        if n.requires_sns:
            badges.append('<span class="badge">SNS 필수</span>')
        if n.requires_login:
            badges.append('<span class="badge">로그인/앱</span>')
        if n.ai_auto_entry_forbidden:
            badges.append('<span class="badge warn">AI 자동응모 금지</span>')
        if n.expired:
            badges.append('<span class="badge warn">마감됨</span>')
        winners = "?" if n.winners is None else f"{n.winners:,}명"
        value = "-" if not n.prize_value_krw else f"{n.prize_value_krw:,}원"
        days = "-" if n.days_left is None else f"{n.days_left}일"
        title = _e(n.title)
        if n.url:
            title = f'<a href="{_e(n.url)}" target="_blank" rel="noopener">{title}</a>'
        rows.append(
            "<tr>"
            f'<td class="num">{n.score:.1f}</td>'
            f"<td>{title}<br><span class='legend'>{''.join(badges)}</span></td>"
            f"<td>{_e(n.organizer or '-')}</td>"
            f"<td>{_e(n.prize or '-')}</td>"
            f'<td class="num">{_e(value)}</td>'
            f'<td class="num">{_e(winners)}</td>'
            f"<td>{_e(n.deadline or '-')}</td>"
            f'<td class="num">{_e(days)}</td>'
            f"<td>{_e(', '.join(n.conditions) or '-')}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def render_result(result: RadarResult) -> str:
    """HTML fragment for a finished analysis."""
    if not result.notices:
        body = "<p class='note'>공고를 찾지 못했습니다. 공고 사이를 <code>---</code> 로 구분해 보세요.</p>"
    else:
        body = (
            "<table><thead><tr>"
            '<th class="num">점수</th><th>제목</th><th>주최</th><th>경품</th>'
            '<th class="num">가치</th><th class="num">인원</th><th>마감</th>'
            '<th class="num">남은</th><th>참여 조건</th>'
            "</tr></thead><tbody>" + _rows_html(result) + "</tbody></table>"
        )
    notes = "".join(f"<div>· {_e(w)}</div>" for w in result.warnings)
    mode = f"{result.mode}" + (f" ({result.model})" if result.model else "")
    return (
        f"<h2 style='font-size:1.1rem;margin-top:28px'>{len(result.notices)}건 · 분석 모드 {_e(mode)}</h2>"
        + body
        + (f"<div class='note'>{notes}</div>" if notes else "")
        + "<div class='legend'>점수 = 1인당 경품 가치(로그 스케일) × 참여 난이도 계수. "
        "마감이 지난 공고는 0점입니다.</div>"
    )


def render_page(text: str = "", result: Optional[RadarResult] = None, *, model: str = "grok-4") -> str:
    """Full HTML page."""
    offline = not os.environ.get("XAI_API_KEY")
    model_options = "".join(
        f'<option value="{m}"{" selected" if m == model else ""}>{m}</option>'
        for m in ("grok-4", "grok-3", "grok-3-mini")
    )
    result_html = render_result(result) if result is not None else ""
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Grok 혜택 레이더 · Grok Benefit Radar</title>
<style>{_CSS}</style>
</head>
<body>
<main>
  <h1>🎯 Grok <span>혜택 레이더</span></h1>
  <p class="lead">한국어 공고·이벤트·경품을 붙여 넣으면 주최·경품·마감·참여 조건을 정리하고 가성비 점수 순으로 보여 줍니다.</p>
  <form method="post" action="/analyze">
    <textarea name="text" placeholder="공고문을 붙여 넣으세요. 여러 건은 --- 로 구분합니다.">{_e(text)}</textarea>
    <div class="row">
      <label for="model">모델</label>
      <select id="model" name="model">{model_options}</select>
      <label><input type="checkbox" name="offline" value="1"> 오프라인 파서</label>
      <button class="primary" type="submit">분석</button>
      <button class="ghost" type="submit" formaction="/demo" formmethod="get">샘플로 채우기</button>
    </div>
    <div class="legend">{'XAI_API_KEY 가 설정되어 있지 않아 규칙 기반 파서로 동작합니다.' if offline else 'XAI_API_KEY 감지됨 — Grok API 로 분석합니다.'}</div>
  </form>
  {result_html}
  <footer>Grok Benefit Radar · MIT License · 로컬에서만 실행됩니다. 공고 본문은 분석 목적 외에 저장되지 않습니다.</footer>
</main>
</body>
</html>"""


class _Handler(BaseHTTPRequestHandler):
    server_version = "GrokBenefitRadar/0.1"
    demo_flag = False
    default_model = "grok-4"

    def log_message(self, fmt: str, *args) -> None:  # quieter, stderr only
        print("[web] " + fmt % args, file=__import__("sys").stderr)

    def _send(self, status: int, body: str, content_type: str = "text/html; charset=utf-8") -> None:
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.startswith("/demo"):
            self._send(200, render_page(load_sample_text(), model=self.default_model))
            return
        if self.path.startswith("/health"):
            self._send(200, "ok", "text/plain; charset=utf-8")
            return
        if self.path in ("/", "/index.html"):
            text = load_sample_text() if self.demo_flag else ""
            self._send(200, render_page(text, model=self.default_model))
            return
        self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self) -> None:  # noqa: N802
        if not self.path.startswith("/analyze"):
            self._send(404, "not found", "text/plain; charset=utf-8")
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace")
        fields = parse_qs(raw)
        text = (fields.get("text") or [""])[0]
        model = (fields.get("model") or [self.default_model])[0]
        offline = bool(fields.get("offline"))
        result = analyze(text, model=model, offline=offline)
        self._send(200, render_page(text, result, model=model))


def serve(host: str = "127.0.0.1", port: int = 8765, *, demo: bool = False, model: Optional[str] = None) -> None:
    """Run the local web UI until Ctrl+C."""
    handler = type("Handler", (_Handler,), {"demo_flag": demo, "default_model": model or "grok-4"})
    httpd = ThreadingHTTPServer((host, port), handler)
    url = f"http://{host}:{port}/"
    print(f"Grok 혜택 레이더 웹 UI: {url}  (Ctrl+C 로 종료)", flush=True)
    print("API 로 분석하려면 XAI_API_KEY 환경변수를 설정하고, 없으면 오프라인 파서로 동작합니다.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n종료합니다.")
    finally:
        httpd.server_close()
