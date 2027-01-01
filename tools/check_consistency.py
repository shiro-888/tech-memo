#!/usr/bin/env python3
"""公開記事のメタ情報と、生成結果（tools/build.py）が揃っているか検査する。

index.html のカードや記事の定型部分は tools/build.py が記事 <head> の
article:* メタから生成する。このスクリプトは、メタの不足と、生成し忘れを CI で落とす。

使い方:
    python tools/check_consistency.py           # 通常（要約の文字数超過は警告）
    python tools/check_consistency.py --strict  # 警告もエラー扱いにする

標準ライブラリのみで動く。依存を増やさないというリポジトリの方針に従う。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import unicodedata
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402  （カテゴリの定義と生成処理を共有する）

CATEGORY_LABELS = build.CATEGORY_LABELS
TITLE_SUFFIX = " — tech-memo"
EXPECTED_CSS_HREF = "../../styles/site.css"
SUMMARY_MIN, SUMMARY_MAX = 80, 120

# 公開記事のディレクトリだけを対象にする。これにより notes/template/ と
# notes/_drafts/ が自動的に外れる。guardrails は下書き PR でも走るので、
# ここを緩めるとカードがまだ無い下書き PR が落ちて /draft が壊れる。
NOTE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-")


def norm(text: str | None) -> str:
    """比較用にテキストを正規化する（空白畳み込み + NFC）。

    HTMLParser は convert_charrefs=True なので文字参照は復元済み。
    日本語は結合文字の有無で見た目が同じでもバイト列が変わるため NFC に寄せる。
    """
    if text is None:
        return ""
    return unicodedata.normalize("NFC", " ".join(text.split()))


class _Base(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._buf: list[str] | None = None

    def _start_capture(self) -> None:
        self._buf = []

    def _end_capture(self) -> str:
        text = "".join(self._buf or [])
        self._buf = None
        return norm(text)

    def handle_data(self, data: str) -> None:
        if self._buf is not None:
            self._buf.append(data)


class ArticleParser(_Base):
    """記事 HTML から <head> のメタ情報と本文冒頭の表示要素を取り出す。"""

    def __init__(self) -> None:
        super().__init__()
        self.lang: str | None = None
        self.title: str | None = None
        self.meta: dict[str, str] = {}
        self.css_hrefs: list[str] = []
        self.h1: str | None = None
        self.badge_class: str | None = None
        self.badge_text: str | None = None
        self.badge_href: str | None = None
        self.has_skip_link = False
        self.has_notice = False
        self.datetime: str | None = None
        self.date_text: str | None = None
        self._pending: str | None = None
        self._in_note_meta = False
        # 図解のインライン SVG にもスクリーンリーダ向けの <title> があるため、
        # SVG の中に入っている間は <head> の <title> と取り違えないようにする。
        self._svg_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        a = dict(attrs)
        cls = a.get("class", "") or ""

        if tag == "svg":
            self._svg_depth += 1
            return

        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "title" and self._svg_depth == 0 and self.title is None:
            self._pending = "title"
            self._start_capture()
        elif tag == "meta" and a.get("name") and a.get("content") is not None:
            self.meta[a["name"]] = norm(a["content"])
        elif tag == "link" and a.get("rel") == "stylesheet":
            self.css_hrefs.append(a.get("href", ""))
        elif tag == "h1" and self.h1 is None:
            self._pending = "h1"
            self._start_capture()
        elif tag == "a" and "skip-link" in cls:
            self.has_skip_link = True
        elif tag == "p" and "site-notice--compact" in cls:
            self.has_notice = True
        elif tag == "p" and "note-meta" in cls:
            self._in_note_meta = True
        elif self._in_note_meta and tag == "a" and "badge-link" in cls:
            self.badge_href = a.get("href")
        elif self._in_note_meta and tag == "span" and "badge" in cls:
            m = re.search(r"badge--(\w+)", cls)
            self.badge_class = m.group(1) if m else None
            self._pending = "badge_text"
            self._start_capture()
        elif self._in_note_meta and tag == "time":
            self.datetime = a.get("datetime")
            self._pending = "date_text"
            self._start_capture()

    def handle_endtag(self, tag: str) -> None:
        if tag == "svg":
            self._svg_depth = max(0, self._svg_depth - 1)
            return
        if self._buf is not None:
            if tag == "title" and self._pending == "title":
                self.title = self._end_capture()
            elif tag == "h1" and self._pending == "h1":
                self.h1 = self._end_capture()
            elif tag == "span" and self._pending == "badge_text":
                self.badge_text = self._end_capture()
            elif tag == "time" and self._pending == "date_text":
                self.date_text = self._end_capture()
            else:
                return
            self._pending = None
        if tag == "p":
            self._in_note_meta = False


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, file: str, line: int | None, msg: str) -> None:
        self.errors.append(_annotate("error", file, line, msg))

    def warn(self, file: str, line: int | None, msg: str) -> None:
        self.warnings.append(_annotate("warning", file, line, msg))


def _annotate(level: str, file: str, line: int | None, msg: str) -> str:
    """GitHub Actions 上では PR の差分に注釈として出る形式で返す。"""
    flat = msg.replace("\n", " ")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        loc = f"file={file}" + (f",line={line}" if line else "")
        return f"::{level} {loc}::{flat}"
    where = f"{file}:{line}" if line else file
    return f"[{level}] {where}: {flat}"


def check() -> Report:
    rep = Report()
    index = (REPO_ROOT / "index.html").read_text(encoding="utf-8")
    if "notes/_drafts/" in index:
        rep.error("index.html", None, "未公開の下書きへリンクしています")

    notes_dir = REPO_ROOT / "notes"
    note_dirs = sorted(
        d for d in notes_dir.iterdir() if d.is_dir() and NOTE_DIR_RE.match(d.name)
    )
    series_orders: Counter[tuple[str, int]] = Counter()

    for d in note_dirs:
        rel = f"notes/{d.name}/index.html"
        article_file = d / "index.html"
        if not article_file.exists():
            rep.error(rel, None, "index.html がありません")
            continue

        ap = ArticleParser()
        ap.feed(article_file.read_text(encoding="utf-8"))
        note = build.Note(article_file)

        date = d.name[:10]
        cat = ap.meta.get("article:category")
        summary = ap.meta.get("article:summary")

        if ap.lang != "ja":
            rep.error(rel, None, f'<html lang="ja"> が必要です（現在: {ap.lang}）')
        for key in ("description", "article:category", "article:summary"):
            if not ap.meta.get(key):
                rep.error(rel, None, f"必須メタ {key} がありません")
        if cat and cat not in CATEGORY_LABELS:
            rep.error(rel, None, f"未知のカテゴリ: {cat}")
        if len(note.points) != 3:
            rep.error(rel, None, f"article:point は3つ必要です（現在: {len(note.points)}）")
        if note.get("verification") not in build.VERIFICATION_LABELS:
            rep.error(rel, None, "article:verification は tested / partial / research のいずれかです")
        if note.series:
            series_orders[(note.series, note.series_order)] += 1
        if EXPECTED_CSS_HREF not in ap.css_hrefs:
            rep.error(rel, None, f"CSS は {EXPECTED_CSS_HREF} を参照してください（現在: {ap.css_hrefs}）")
        if ap.h1 and ap.title and ap.title != ap.h1 + TITLE_SUFFIX:
            rep.error(rel, None, f"<title> は「<h1> + {TITLE_SUFFIX!r}」にしてください（現在: {ap.title!r}）")
        if not ap.has_skip_link:
            rep.error(rel, None, "スキップリンク（.skip-link）がありません")
        if not ap.has_notice:
            rep.error(rel, None, "AI生成の注意書き（.site-notice--compact）がありません")
        if ap.datetime != date:
            rep.error(rel, None, f"<time datetime={ap.datetime!r}> がディレクトリ名の日付 {date} と不一致")
        if summary and not (SUMMARY_MIN <= len(summary) <= SUMMARY_MAX):
            rep.warn(rel, None, f"article:summary が {len(summary)} 字（推奨 {SUMMARY_MIN}〜{SUMMARY_MAX} 字）")

    for (series, order), count in series_orders.items():
        if count > 1:
            rep.error("index.html", None, f"シリーズ「{series}」の順番 {order} が重複しています")

    if not rep.errors:
        for path in build.stale_files():
            rel = str(path.relative_to(REPO_ROOT))
            rep.error(rel, None, "生成結果が古いです。python3 tools/build.py を実行してください")

    _print_tag_report(note_dirs)
    return rep


def _print_tag_report(note_dirs: list[Path]) -> None:
    """タグ頻度を出力する。タグ別ページを作る価値が出たか判断する材料。"""
    counter: Counter[str] = Counter()
    for d in note_dirs:
        f = d / "index.html"
        if not f.exists():
            continue
        m = re.search(r'<meta name="article:tags" content="([^"]*)"', f.read_text(encoding="utf-8"))
        if m:
            counter.update(norm(t) for t in m.group(1).split(",") if t.strip())
    if not counter:
        return
    repeated = [(t, n) for t, n in counter.most_common() if n > 1]
    singles = len(counter) - len(repeated)
    print(f"\nタグ: {len(counter)} 種 / 1記事のみ {singles} 種")
    if repeated:
        print("  2記事以上: " + ", ".join(f"{t}×{n}" for t, n in repeated))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="警告もエラーとして扱う")
    args = parser.parse_args()

    rep = check()

    for line in rep.warnings:
        print(line)
    for line in rep.errors:
        print(line)

    failed = bool(rep.errors) or (args.strict and rep.warnings)
    print(
        f"\n結果: エラー {len(rep.errors)} 件 / 警告 {len(rep.warnings)} 件"
        + ("" if not args.strict else "（--strict: 警告もエラー扱い）")
    )
    if failed:
        print("記事のメタ情報か生成結果に問題があります。")
        return 1
    print("記事のメタ情報と生成結果は揃っています。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
