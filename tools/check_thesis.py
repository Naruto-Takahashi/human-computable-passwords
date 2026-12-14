#!/usr/bin/env python3
"""卒論（docs/thesis/）の原稿と組版結果を検査する．問題があれば終了コード 1．

    python3 tools/check_thesis.py            # 原稿だけ（どこでも動く）
    python3 tools/check_thesis.py --log      # 組んだあとのログも見る（make thesis が呼ぶ）

検査すること:
- 本文にリポジトリの内部の呼び名（C1〜C7・R1・R2・G1・経路A〜C）が出ていない（style.md の「用語」）
- 移行前の書き方（Markdown の参照 @fig: など，Typst の記法）が残っていない
- 組版のログに，未定義の参照・引用，重複したラベル，はみ出した行，出せない文字がない
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
THESIS = ROOT / "docs/thesis"
SOURCES = sorted([*(THESIS / "chapters").glob("*.tex"), *(THESIS / "figures").glob("*.tex"), THESIS / "main.tex", THESIS / "meta.tex"])
LOGS = [THESIS / "build/main.log"]

INTERNAL = re.compile(r"(?<![A-Za-z0-9_\\{^])(C[1-7]|R[12]|G1)(?![0-9A-Za-z])|経路[A-C]")
LEFTOVER = re.compile(r"@(fig|tbl|eq|sec):|\{=typst\}|#figure|#import")
LOG_PROBLEMS = [
    (re.compile(r"(Reference|Citation) `?'?[^ ]+' on page \d+ undefined"), "未定義の参照・引用"),
    (re.compile(r"There were undefined references"), "未定義の参照"),
    (re.compile(r"multiply[- ]defined"), "重複したラベル"),
    (re.compile(r"Overfull \\hbox \((\d+\.\d+)pt too wide\)"), "行のはみ出し"),
    (re.compile(r"Missing character"), "フォントに無い文字"),
    (re.compile(r"Please \(re\)run Biber"), "biber が回っていない"),
]
OVERFULL_TOLERANCE_PT = 1.0


def strip_comment(line: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", line)


def check_sources() -> list[str]:
    errors = []
    for path in SOURCES:
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            body = strip_comment(line)
            for pat, what in ((INTERNAL, "内部の呼び名"), (LEFTOVER, "移行前の書き方")):
                m = pat.search(body)
                if m:
                    errors.append(f"{path.relative_to(ROOT)}:{no}: {what}「{m.group(0)}」")
    return errors


def check_logs() -> list[str]:
    errors = []
    for log in LOGS:
        if not log.exists():
            errors.append(f"{log.relative_to(ROOT)} がない（先に組む）")
            continue
        text = log.read_text(encoding="utf-8", errors="replace")
        for pat, what in LOG_PROBLEMS:
            for m in pat.finditer(text):
                if what == "行のはみ出し" and float(m.group(1)) <= OVERFULL_TOLERANCE_PT:
                    continue
                errors.append(f"{log.relative_to(ROOT)}: {what}: {m.group(0)}")
    return errors


def main() -> int:
    errors = check_sources()
    if "--log" in sys.argv[1:]:
        errors += check_logs()
    for e in errors:
        print(f"[NG] {e}")
    if errors:
        return 1
    print(f"[OK] 卒論の検査（原稿 {len(SOURCES)} ファイル{'・ログ' if '--log' in sys.argv[1:] else ''}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
