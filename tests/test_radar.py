"""Unit tests for grok-benefit-radar.

Run with::

    python3 -m unittest discover -s tests

No network access and no API key are needed: the Grok client is exercised
through an injected fake transport.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from grok_benefit_radar import analyze  # noqa: E402
from grok_benefit_radar.cli import main  # noqa: E402
from grok_benefit_radar.demo import load_sample_text, sample_path  # noqa: E402
from grok_benefit_radar.engine import demo_text  # noqa: E402
from grok_benefit_radar.grok_client import (  # noqa: E402
    GrokClient,
    GrokError,
    parse_model_json,
)
from grok_benefit_radar.models import BenefitNotice  # noqa: E402
from grok_benefit_radar.parser import (  # noqa: E402
    parse_date,
    parse_krw,
    parse_notice,
    parse_notices,
    split_notices,
)
from grok_benefit_radar.render import (  # noqa: E402
    format_json,
    format_markdown,
    format_table,
)
from grok_benefit_radar.scoring import score_notice, score_notices  # noqa: E402
from grok_benefit_radar.web import render_page, render_result  # noqa: E402

TODAY = dt.date(2026, 12, 7)
SAMPLE = load_sample_text()


class SampleDataTests(unittest.TestCase):
    def test_sample_file_exists(self):
        self.assertIsNotNone(sample_path())
        self.assertGreater(len(SAMPLE.strip()), 200)

    def test_split_notices(self):
        blocks = split_notices(SAMPLE)
        self.assertEqual(len(blocks), 8)

    def test_parse_all_notices(self):
        notices = parse_notices(SAMPLE)
        self.assertEqual(len(notices), 8)
        titles = [n.title for n in notices]
        self.assertTrue(any("AI 아이디어" in t for t in titles))
        for notice in notices:
            self.assertTrue(notice.title)
            self.assertIsInstance(notice.conditions, list)

    def test_first_notice_fields(self):
        notice = parse_notices(SAMPLE)[0]
        self.assertIn("AI 아이디어 공모전", notice.title)
        self.assertEqual(notice.organizer, "과학기술정보통신부")
        self.assertEqual(notice.deadline, "2026-12-24")
        self.assertEqual(notice.prize_value_krw, 3_000_000)
        self.assertEqual(notice.winners, 15)
        self.assertTrue(notice.ai_auto_entry_forbidden)
        self.assertTrue(notice.requires_login)  # 본인인증
        self.assertFalse(notice.requires_sns)
        self.assertTrue(notice.url.startswith("https://example.go.kr/"))

    def test_sns_notice(self):
        notices = parse_notices(SAMPLE)
        emart = next(n for n in notices if "이마트" in n.title)
        self.assertTrue(emart.requires_sns)
        self.assertTrue(emart.requires_login)
        self.assertEqual(emart.winners, 10)
        self.assertEqual(emart.prize_value_krw, 500_000)
        self.assertEqual(emart.deadline, "2026-12-20")

    def test_notice_without_deadline_keyword(self):
        survey = next(n for n in parse_notices(SAMPLE) if "설문" in n.title)
        self.assertIsNone(survey.deadline)
        self.assertEqual(survey.winners, 300)
        self.assertEqual(survey.prize_value_krw, 10_000)


class ParserUnitTests(unittest.TestCase):
    def test_parse_krw(self):
        cases = {
            "10만원 상품권": 100_000,
            "1,500,000원": 1_500_000,
            "100만원 상당": 1_000_000,
            "2억원": 200_000_000,
            "5천원": 5_000,
            "가격 없음": None,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_krw(text), expected)

    def test_parse_date_formats(self):
        self.assertEqual(parse_date("2026-12-31 18:00", today=TODAY), dt.date(2026, 12, 31))
        self.assertEqual(parse_date("2026.12.31", today=TODAY), dt.date(2026, 12, 31))
        self.assertEqual(parse_date("2026년 12월 31일", today=TODAY), dt.date(2026, 12, 31))
        self.assertEqual(parse_date("12/18", today=TODAY), dt.date(2026, 12, 18))
        self.assertEqual(parse_date("12월 18일", today=TODAY), dt.date(2026, 12, 18))
        self.assertIsNone(parse_date("마감 없음", today=TODAY))

    def test_parse_single_block(self):
        block = (
            "테스트 이벤트\n주최: 테스트기관\n경품: 1인 20만원 상품권\n"
            "마감: 2026-12-25\n참여 조건: 로그인, 해시태그 게시\n총 50명 추첨"
        )
        notice = parse_notice(block)
        self.assertEqual(notice.title, "테스트 이벤트")
        self.assertEqual(notice.organizer, "테스트기관")
        self.assertEqual(notice.winners, 50)
        self.assertEqual(len(notice.conditions), 2)
        self.assertTrue(notice.requires_sns)
        self.assertFalse(notice.ai_auto_entry_forbidden)

    def test_empty_block_returns_none(self):
        self.assertIsNone(parse_notice("   \n  "))


class ScoringTests(unittest.TestCase):
    def test_expired_scores_zero(self):
        notice = BenefitNotice(
            title="지난 이벤트", prize_value_krw=1_000_000, winners=1, deadline="2026-11-30"
        )
        score_notice(notice, today=TODAY)
        self.assertTrue(notice.expired)
        self.assertEqual(notice.score, 0.0)
        self.assertEqual(notice.days_left, -7)

    def test_bigger_prize_scores_higher(self):
        small = BenefitNotice(title="small", prize_value_krw=10_000, winners=1, deadline="2026-12-31")
        big = BenefitNotice(title="big", prize_value_krw=500_000, winners=1, deadline="2026-12-31")
        score_notice(small, today=TODAY)
        score_notice(big, today=TODAY)
        self.assertGreater(big.score, small.score)

    def test_more_winners_lowers_score(self):
        one = BenefitNotice(title="one", prize_value_krw=1_000_000, winners=1, deadline="2026-12-31")
        thousand = BenefitNotice(title="many", prize_value_krw=1_000_000, winners=1000, deadline="2026-12-31")
        score_notice(one, today=TODAY)
        score_notice(thousand, today=TODAY)
        self.assertGreater(one.score, thousand.score)
        self.assertEqual(thousand.score_breakdown["per_winner_krw"], 1000)

    def test_effort_penalty_applied(self):
        plain = BenefitNotice(title="plain", prize_value_krw=200_000, winners=5, deadline="2026-12-31")
        effort = BenefitNotice(
            title="effort", prize_value_krw=200_000, winners=5, deadline="2026-12-31",
            requires_sns=True, requires_login=True,
        )
        score_notice(plain, today=TODAY)
        score_notice(effort, today=TODAY)
        self.assertLess(effort.score, plain.score)
        self.assertLess(effort.score_breakdown["effort_multiplier"], 1.0)

    def test_sorted_descending(self):
        notices = parse_notices(SAMPLE)
        ranked = score_notices(notices, today=TODAY)
        self.assertEqual(ranked, sorted(ranked, key=lambda n: -n.score))
        self.assertGreater(ranked[0].score, 0)
        expired = [n for n in ranked if n.expired]
        self.assertEqual(len(expired), 1)
        self.assertEqual(expired[0].score, 0.0)


class ModelTests(unittest.TestCase):
    def test_from_dict_coerces_types(self):
        notice = BenefitNotice.from_dict(
            {
                "title": "테스트",
                "winners": "1,000",
                "prize_value_krw": "50000원",
                "requires_sns": "true",
                "requires_login": "false",
                "conditions": "로그인 · 팔로우",
                "deadline": "2026-12-31",
                "ai_auto_entry_forbidden": True,
            }
        )
        self.assertEqual(notice.winners, 1000)
        self.assertEqual(notice.prize_value_krw, 50000)
        self.assertTrue(notice.requires_sns)
        self.assertFalse(notice.requires_login)
        self.assertEqual(notice.conditions, ["로그인", "팔로우"])
        self.assertEqual(notice.deadline, "2026-12-31")
        self.assertTrue(notice.ai_auto_entry_forbidden)

    def test_to_dict_keys(self):
        data = BenefitNotice(title="x").to_dict()
        for key in ("title", "organizer", "prize", "deadline", "score", "conditions"):
            self.assertIn(key, data)
        json.dumps(data)  # must be serializable


class GrokClientTests(unittest.TestCase):
    def _client(self, content):
        calls = []

        def transport(url, headers, payload, timeout):
            calls.append((url, headers, payload))
            return {"choices": [{"message": {"content": content}}]}

        client = GrokClient(api_key="test-key", model="grok-4", transport=transport)
        return client, calls

    def test_extract_parses_json(self):
        content = json.dumps(
            {
                "notices": [
                    {
                        "title": "Grok 추출 공고",
                        "organizer": "테스트기관",
                        "prize": "1인 30만원 상품권",
                        "prize_value_krw": 300000,
                        "winners": 3,
                        "deadline": "2026-12-30",
                        "conditions": ["로그인"],
                        "requires_sns": False,
                        "requires_login": True,
                        "ai_auto_entry_forbidden": False,
                        "url": "https://example.com/x",
                    }
                ]
            },
            ensure_ascii=False,
        )
        client, calls = self._client(content)
        notices = client.extract("아무 공고 텍스트")
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices[0].title, "Grok 추출 공고")
        self.assertEqual(notices[0].winners, 3)
        self.assertEqual(notices[0].source, "grok:grok-4")
        self.assertEqual(len(calls), 1)
        url, headers, payload = calls[0]
        self.assertTrue(url.endswith("/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer test-key")
        self.assertEqual(payload["model"], "grok-4")

    def test_parse_fenced_json(self):
        raw = '```json\n{"notices": [{"title": "A"}]}\n```'
        items = parse_model_json(raw)
        self.assertEqual(items[0]["title"], "A")

    def test_parse_prose_wrapped(self):
        raw = '결과입니다: {"notices": [{"title": "B"}]} 이상입니다.'
        self.assertEqual(parse_model_json(raw)[0]["title"], "B")

    def test_parse_single_object(self):
        self.assertEqual(parse_model_json('{"title": "C"}')[0]["title"], "C")

    def test_parse_invalid_raises(self):
        with self.assertRaises(GrokError):
            parse_model_json("JSON 아님")

    def test_missing_key_raises(self):
        with self.assertRaises(GrokError):
            GrokClient(api_key=None if not __import__("os").environ.get("XAI_API_KEY") else "")

    def test_api_error_surfaces(self):
        def transport(url, headers, payload, timeout):
            raise GrokError("xAI API HTTP 401: bad key")

        client = GrokClient(api_key="k", transport=transport)
        with self.assertRaises(GrokError):
            client.extract("텍스트")


class EngineTests(unittest.TestCase):
    def test_offline_analyze_flags_and_scores(self):
        result = analyze(SAMPLE, offline=True, today=TODAY)
        self.assertEqual(result.mode, "heuristic")
        self.assertEqual(len(result.notices), 8)
        self.assertTrue(any("규칙 기반" in w for w in result.warnings))
        top = result.notices[0]
        self.assertGreaterEqual(top.score, result.notices[-1].score)

    def test_empty_input_warns(self):
        result = analyze("   ", offline=True)
        self.assertEqual(result.notices, [])
        self.assertTrue(result.warnings)

    def test_grok_failure_falls_back(self):
        def transport(url, headers, payload, timeout):
            raise GrokError("network down")

        client = GrokClient(api_key="k", transport=transport)
        result = analyze(SAMPLE, client=client, today=TODAY)
        self.assertEqual(result.mode, "heuristic")
        self.assertEqual(len(result.notices), 8)
        self.assertTrue(any("대체" in w for w in result.warnings))

    def test_grok_success_path(self):
        payload = json.dumps({"notices": [{"title": "API 공고", "prize_value_krw": 100000, "winners": 2, "deadline": "2026-12-20"}]}, ensure_ascii=False)

        def transport(url, headers, p, timeout):
            return {"choices": [{"message": {"content": payload}}]}

        client = GrokClient(api_key="k", transport=transport)
        result = analyze("아무 텍스트", client=client, today=TODAY)
        self.assertEqual(result.mode, "grok")
        self.assertEqual(result.notices[0].title, "API 공고")
        self.assertGreater(result.notices[0].score, 0)

    def test_demo_text_is_sample(self):
        self.assertIn("이마트", demo_text())


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.notices = score_notices(parse_notices(SAMPLE), today=TODAY)

    def test_table_has_headers_and_rows(self):
        table = format_table(self.notices)
        for header in ("제목", "주최", "경품", "점수", "AI자동"):
            self.assertIn(header, table)
        self.assertEqual(table.count("\n"), len(self.notices) + 3)

    def test_empty_table(self):
        self.assertEqual(format_table([]), "(공고 없음)")

    def test_markdown_rows(self):
        md = format_markdown(self.notices)
        lines = md.strip().splitlines()
        self.assertTrue(lines[0].startswith("| #"))
        self.assertEqual(len(lines), len(self.notices) + 2)

    def test_json_output(self):
        result = analyze(SAMPLE, offline=True, today=TODAY)
        payload = json.loads(format_json(result))
        self.assertEqual(payload["count"], 8)
        self.assertIn("notices", payload)
        self.assertIn("score_breakdown", payload["notices"][0])


class CliTests(unittest.TestCase):
    def test_demo_json_to_file(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.json"
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                code = main(["--demo", "--format", "json", "-o", str(out), "--offline"])
            self.assertEqual(code, 0)
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(payload["count"], 8)

    def test_demo_table_stdout(self):
        buffer = io.StringIO()
        with redirect_stderr(io.StringIO()), redirect_stdout(buffer):
            code = main(["--demo", "--offline"])
        self.assertEqual(code, 0)
        self.assertIn("점수", buffer.getvalue())

    def test_stdin_input(self):
        import io as _io

        original = sys.stdin
        sys.stdin = _io.StringIO("테스트 공고\n주최: 기관\n경품: 1만원\n마감: 2026-12-31\n")
        try:
            buffer = io.StringIO()
            with redirect_stderr(io.StringIO()), redirect_stdout(buffer):
                code = main(["--format", "json", "--offline"])
        finally:
            sys.stdin = original
        self.assertEqual(code, 0)
        payload = json.loads(buffer.getvalue())
        self.assertEqual(payload["count"], 1)


class WebTests(unittest.TestCase):
    def test_page_has_form(self):
        page = render_page()
        self.assertIn("<form", page)
        self.assertIn("혜택 레이더", page)
        self.assertIn("grok-4", page)

    def test_result_fragment_lists_notices(self):
        result = analyze(SAMPLE, offline=True, today=TODAY)
        fragment = render_result(result)
        self.assertIn("<table>", fragment)
        self.assertIn("이마트", fragment)
        self.assertIn("마감됨", fragment)

    def test_result_escapes_html(self):
        result = analyze("공고\n제목 <script>alert(1)</script>\n경품: 1만원", offline=True, today=TODAY)
        fragment = render_result(result)
        self.assertNotIn("<script>alert(1)</script>", fragment)


if __name__ == "__main__":
    unittest.main(verbosity=2)
