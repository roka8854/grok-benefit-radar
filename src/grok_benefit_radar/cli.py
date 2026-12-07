"""Command line entry point.

Usage examples::

    python -m grok_benefit_radar --demo
    python -m grok_benefit_radar notices.txt --format json -o out.json
    python -m grok_benefit_radar --demo --serve --port 8765
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional, Sequence

from .engine import analyze
from .grok_client import DEFAULT_MODEL, GrokError
from .render import format_json, format_markdown, format_table

__all__ = ["main", "build_parser"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grok-benefit-radar",
        description="한국어 공고·이벤트·혜택을 Grok 으로 구조화하고 가성비 점수로 정렬합니다.",
    )
    parser.add_argument(
        "input",
        nargs="?",
        help="공고 텍스트 파일 경로 ('-' 이면 표준입력). 생략하면 --demo 또는 표준입력 사용",
    )
    parser.add_argument("--demo", action="store_true", help="내장 샘플 공고로 바로 실행")
    parser.add_argument(
        "--format",
        choices=("table", "json", "md"),
        default="table",
        help="출력 형식 (기본: table)",
    )
    parser.add_argument("-o", "--out", help="결과를 파일로 저장")
    parser.add_argument(
        "--model",
        default=None,
        help=f"Grok 모델 이름 (기본: {DEFAULT_MODEL}, 예: grok-3)",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="API 를 호출하지 않고 규칙 기반 파서만 사용",
    )
    parser.add_argument(
        "--min-score", type=float, default=None, help="이 점수 미만 공고는 숨김"
    )
    parser.add_argument(
        "--serve", action="store_true", help="로컬 웹 UI 실행 (기본 포트 8765)"
    )
    parser.add_argument("--port", type=int, default=8765, help="웹 UI 포트")
    parser.add_argument(
        "--host", default="127.0.0.1", help="웹 UI 바인딩 주소 (기본: 로컬만)"
    )
    parser.add_argument("-q", "--quiet", action="store_true", help="경고 메시지 숨김")
    return parser


def _read_input(args: argparse.Namespace) -> str:
    if args.demo:
        return ""
    if args.input and args.input != "-":
        with open(args.input, "r", encoding="utf-8") as handle:
            return handle.read()
    if args.input == "-" or not sys.stdin.isatty():
        data = sys.stdin.read()
        if data.strip():
            return data
    raise SystemExit(
        "분석할 텍스트가 없습니다. 파일 경로를 주거나, --demo 를 쓰거나, 표준입력으로 전달하세요."
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    if args.serve:
        from .web import serve

        serve(host=args.host, port=args.port, demo=args.demo, model=args.model)
        return 0

    if not args.demo and not args.input and sys.stdin.isatty():
        build_parser().print_help()
        return 2

    try:
        text = _read_input(args)
    except SystemExit as exc:
        print(exc.code, file=sys.stderr)
        return 2

    try:
        result = analyze(
            text,
            demo=args.demo,
            model=args.model,
            offline=args.offline,
        )
    except GrokError as exc:
        print(f"[오류] {exc}", file=sys.stderr)
        return 1

    if args.min_score is not None:
        result.notices = [n for n in result.notices if n.score >= args.min_score]

    if not args.quiet:
        for warning in result.warnings:
            print(f"[안내] {warning}", file=sys.stderr)
        print(
            f"[모드] {result.mode}"
            + (f" ({result.model})" if result.model else "")
            + f" · 공고 {len(result.notices)}건",
            file=sys.stderr,
        )

    if args.format == "json":
        output = format_json(result)
    elif args.format == "md":
        output = format_markdown(result.notices)
    else:
        output = format_table(result.notices)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(output + "\n")
        if not args.quiet:
            print(f"[저장] {args.out}", file=sys.stderr)
    else:
        print(output)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
