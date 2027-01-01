#!/usr/bin/env python3
"""記事の <head> のメタ情報から、一覧と記事の定型部分を生成する。

手で書くのは記事本文と <meta name="article:*"> だけ。次の部分はこのスクリプトが
`<!-- gen:名前 -->` 〜 `<!-- /gen:名前 -->` の間に書き出すので、直接編集しない。

- index.html: 絞り込みのチップ、新着カード、年月ごとの一覧
- 記事: 日付とタグの行、3行でわかる欄、目次、関連記事、スクリプト読み込み
- 記事の h2 / h3: id が無ければ付ける（既にある id は変えない）

使い方:
    python3 tools/build.py          # 書き換える
    python3 tools/build.py --check  # 書き換えが必要なら失敗する（CI 用）

標準ライブラリのみで動く。何度実行しても結果は同じ。
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import urllib.parse
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-")

# カテゴリ値 → 表示名。styles/site.css の --cat-* と対応する。並び順はチップの順。
CATEGORY_LABELS = {
    "agent": "AIエージェント・開発支援",
    "model": "AIモデル・基礎技術",
    "aiops": "AI運用・活用",
    "web": "Web開発",
    "security": "セキュリティ",
    "tools": "ツール",
    "design": "設計",
    "infra": "インフラ",
    "misc": "その他",
}
# 情報の時点からこの日数を過ぎた記事には、画面で注意を出す（scripts/note.js）。
FAST_MOVING = {"agent", "model", "aiops", "security"}
STALE_DAYS_FAST, STALE_DAYS = 180, 365

VERIFICATION_LABELS = {
    "tested": "手元で実行して確認",
    "partial": "一部を手元で確認",
    "research": "資料調査のみ（手元では未検証）",
}
RECENT = 5          # トップに大きいカードで出す件数
RELATED = 3         # 記事末尾の関連記事の件数
COMMON_TAG_MIN = 3  # トップにチップとして出すタグの最小記事数

e = html.escape


class Note:
    def __init__(self, path: Path):
        self.path = path
        self.dir = path.parent.name
        self.date = self.dir[:10]
        self.src = path.read_text(encoding="utf-8")
        head = self.src.split("</head>", 1)[0]
        self.metas: list[tuple[str, str]] = [
            (k, html.unescape(v))
            for k, v in re.findall(r'<meta name="article:([\w-]+)" content="([^"]*)">', head)
        ]
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", self.src, re.S)
        self.title = plain(h1[1]) if h1 else self.dir
        self.category = self.get("category", "misc")
        self.summary = self.get("summary")
        self.tags = [t.strip() for t in self.get("tags").split(",") if t.strip()]
        self.points = [v for k, v in self.metas if k == "point"]
        self.series = self.get("series")
        self.series_order = int(self.get("series-order") or 0)

    def get(self, key: str, default: str = "") -> str:
        return next((v for k, v in self.metas if k == key), default)


def plain(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def load_notes() -> list[Note]:
    notes = [
        Note(d / "index.html")
        for d in (ROOT / "notes").iterdir()
        if d.is_dir() and NOTE_DIR_RE.match(d.name) and (d / "index.html").exists()
    ]
    return sorted(notes, key=lambda n: n.dir, reverse=True)


def block(name: str, body: str) -> str:
    return f"<!-- gen:{name} -->\n{body}\n<!-- /gen:{name} -->"


def block_re(name: str) -> re.Pattern:
    return re.compile(rf"<!-- gen:{name} -->.*?<!-- /gen:{name} -->", re.S)


def put(src: str, name: str, body: str, anchor: str, where: str) -> str:
    """生成ブロックを置き換える。無ければ anchor の後ろ(after)か前(before)に入れる。"""
    new = block(name, body)
    if block_re(name).search(src):
        return block_re(name).sub(lambda _: new, src, count=1)
    m = re.search(anchor, src, re.S)
    if not m:
        raise SystemExit(f"gen:{name} を入れる位置がありません: {anchor}")
    at = m.end() if where == "after" else m.start()
    sep = ("\n", "") if where == "after" else ("", "\n")
    return src[:at] + sep[0] + new + sep[1] + src[at:]


# ─────── 記事ページ ───────

def badge(cat: str) -> str:
    return f'<span class="badge badge--{cat}">{e(CATEGORY_LABELS.get(cat, cat))}</span>'


def tag_links(tags: list[str], base: str) -> str:
    items = "".join(
        f'<li><a href="{base}?tag={urllib.parse.quote(t)}">#{e(t)}</a></li>' for t in tags
    )
    return f'<ul class="note-card__tags">{items}</ul>' if tags else ""


def meta_block(n: Note) -> str:
    asof = n.get("asof", n.date)
    days = STALE_DAYS_FAST if n.category in FAST_MOVING else STALE_DAYS
    updated = n.get("updated")
    extra = f"<span>更新 {e(updated)}</span>" if updated else ""
    return (
        f'      <p class="note-meta" data-asof="{e(asof)}" data-stale-days="{days}">\n'
        f'        <a class="badge-link" href="../../index.html?cat={n.category}">{badge(n.category)}</a>\n'
        f'        <time datetime="{n.date}">{n.date}</time>\n'
        f"        {extra}<span>情報の時点 {e(asof)}</span>\n"
        f"      </p>\n"
        f"      {tag_links(n.tags, '../../index.html')}"
    )


def summary_block(n: Note) -> str:
    points = "\n".join(f"          <li>{e(p)}</li>" for p in n.points)
    rows = []
    if n.get("usecase"):
        rows.append(f"<dt>使いどころ</dt><dd>{e(n.get('usecase'))}</dd>")
    ver = VERIFICATION_LABELS.get(n.get("verification"))
    if ver:
        rows.append(f"<dt>検証</dt><dd>{e(ver)}</dd>")
    return (
        '      <aside class="note-summary" aria-label="3行でわかる">\n'
        '        <p class="note-summary__title">3行でわかる</p>\n'
        f"        <ul>\n{points}\n        </ul>\n"
        f"        <dl>{''.join(rows)}</dl>\n"
        "      </aside>"
    )


HEADING_RE = re.compile(r"<(h[23])([^>]*)>(.*?)</\1>", re.S)


def add_heading_ids(src: str) -> tuple[str, list[tuple[int, str, str]]]:
    """<article> 内の h2/h3 に id を付け、(階層, id, 見出し) の一覧を返す。"""
    m = re.search(r"<article>.*?</article>", src, re.S)
    if not m:
        return src, []
    body = m[0]
    used = set(re.findall(r'\sid="([^"]*)"', src))
    toc: list[tuple[int, str, str]] = []

    def rep(h: re.Match) -> str:
        tag, attrs, inner = h[1], h[2], h[3]
        text = plain(inner)
        found = re.search(r'\sid="([^"]*)"', attrs)
        if found:
            ident = found[1]
        else:
            base = re.sub(r"[^\w]+", "-", text).strip("-").lower() or "section"
            ident, i = base, 2
            while ident in used:
                ident, i = f"{base}-{i}", i + 1
            used.add(ident)
            attrs += f' id="{ident}"'
        toc.append((int(tag[1]), ident, text))
        return f"<{tag}{attrs}>{inner}</{tag}>"

    body = HEADING_RE.sub(rep, body)
    return src[: m.start()] + body + src[m.end() :], toc


def toc_block(toc: list[tuple[int, str, str]]) -> str:
    if len(toc) < 3:
        return ""
    items = "\n".join(
        f'          <li class="toc__h{level}"><a href="#{ident}">{e(text)}</a></li>'
        for level, ident, text in toc
    )
    return (
        '      <details class="toc" open>\n'
        "        <summary>目次</summary>\n"
        f"        <ul>\n{items}\n        </ul>\n"
        "      </details>"
    )


def related(n: Note, notes: list[Note]) -> list[Note]:
    freq = Counter(t for x in notes for t in x.tags)
    scored = []
    for x in notes:
        if x is n or (n.series and x.series == n.series):
            continue
        # 珍しいタグが一致するほど、内容が近いとみなす
        score = sum(6 / freq[t] for t in set(n.tags) & set(x.tags))
        score += 1 if x.category == n.category else 0
        if score:
            scored.append((score, x.dir, x))
    return [x for *_, x in sorted(scored, reverse=True)[:RELATED]]


def link(x: Note) -> str:
    return f'<a href="../{x.dir}/index.html">{e(x.title)}</a>'


def nav_block(n: Note, notes: list[Note]) -> str:
    out = ['    <nav class="note-nav" aria-label="関連する記事">']
    if n.series:
        members = sorted((x for x in notes if x.series == n.series), key=lambda x: x.series_order)
        out.append(f"      <h2>シリーズ「{e(n.series)}」</h2>\n      <ol>")
        for x in members:
            body = f'<strong aria-current="page">{e(x.title)}</strong>' if x is n else link(x)
            out.append(f"        <li>{body}</li>")
        out.append("      </ol>")
    rel = related(n, notes)
    if rel:
        out.append("      <h2>関連記事</h2>\n      <ul>")
        out += [f"        <li>{link(x)}</li>" for x in rel]
        out.append("      </ul>")
    i = notes.index(n)  # 新しい順
    out.append('      <p class="note-nav__pager">')
    if i + 1 < len(notes):
        out.append(f'        <span class="note-nav__prev">&larr; 前の記事 {link(notes[i + 1])}</span>')
    if i > 0:
        out.append(f'        <span class="note-nav__next">次の記事 &rarr; {link(notes[i - 1])}</span>')
    out.append("      </p>\n    </nav>")
    return "\n".join(out)


def script_block(src: str) -> str:
    tags = []
    if 'class="language-' in src:
        tags.append('  <script src="../../scripts/prism.js"></script>')
    tags.append('  <script src="../../scripts/note.js"></script>')
    return "\n".join(tags)


def render_note(n: Note, notes: list[Note]) -> str:
    src = n.src
    # 初回はテンプレート由来の手書きの note-meta を生成ブロックに置き換える
    if not block_re("meta").search(src):
        src, count = re.subn(
            r'[ \t]*<p class="note-meta">.*?</p>',
            "<!-- gen:meta -->\n<!-- /gen:meta -->",
            src, count=1, flags=re.S,
        )
        if not count:
            raise SystemExit(f"{n.dir}: note-meta がありません")
    src = put(src, "meta", meta_block(n), r"$^", "after")
    src, toc = add_heading_ids(src)
    head_blocks = "\n".join(b for b in (summary_block(n) if n.points else "", toc_block(toc)) if b)
    src = put(
        src, "summary", head_blocks,
        r'<p class="site-notice site-notice--compact" role="note">.*?</p>', "after",
    )
    src = put(src, "nav", nav_block(n, notes), r"</article>", "after")
    src = put(src, "scripts", script_block(src), r"</body>", "before")
    return src


# ─────── トップページ ───────

def filters_block(notes: list[Note]) -> str:
    cats = Counter(n.category for n in notes)
    out = ['    <ul class="category-filter" role="toolbar" aria-label="カテゴリで絞り込み">']
    chips = [("all", "すべて", len(notes))] + [
        (c, label, cats[c]) for c, label in CATEGORY_LABELS.items() if cats[c]
    ]
    for value, label, count in chips:
        on = "true" if value == "all" else "false"
        out.append(
            f'      <li role="presentation"><button type="button" class="category-filter__chip" '
            f'data-filter="{value}" aria-pressed="{on}">{e(label)} <small>{count}</small></button></li>'
        )
    out.append("    </ul>")
    tags = Counter(t for n in notes for t in n.tags)
    common = sorted((t for t in tags if tags[t] >= COMMON_TAG_MIN), key=lambda t: (-tags[t], t))
    if common:
        out.append('    <ul class="tag-filter" aria-label="よく使うタグで絞り込み">')
        out += [
            f'      <li><button type="button" class="tag-filter__chip" data-tag="{e(t)}" '
            f'aria-pressed="false">#{e(t)} <small>{tags[t]}</small></button></li>'
            for t in common
        ]
        out.append("    </ul>")
    return "\n".join(out)


def list_block(notes: list[Note]) -> str:
    out = ['    <section class="recent" aria-labelledby="recent-heading">',
           '      <h2 id="recent-heading">新着</h2>',
           '      <ul class="note-list">']
    for n in notes[:RECENT]:
        out.append(
            f'        <li class="note-card" data-category="{n.category}">\n'
            f'          <div class="note-card__head">{badge(n.category)}'
            f'<time datetime="{n.date}">{n.date}</time></div>\n'
            f'          <h3 class="note-card__title"><a href="notes/{n.dir}/index.html">{e(n.title)}</a></h3>\n'
            f'          <p class="note-card__summary">{e(n.summary)}</p>\n'
            f"          {tag_links(n.tags, 'index.html')}\n"
            f"        </li>"
        )
    out += ["      </ul>", "    </section>", '    <section class="archive" aria-labelledby="archive-heading">',
            '      <h2 id="archive-heading">すべてのノート</h2>']
    month = None
    for n in notes:
        if n.date[:7] != month:
            if month:
                out += ["        </ul>", "      </div>"]
            month = n.date[:7]
            out += ['      <div class="archive__month">',
                    f"        <h3>{month[:4]}年{int(month[5:])}月</h3>",
                    '        <ul class="note-rows">']
        search = " ".join([n.title, n.summary, n.get("usecase"), *n.points, *n.tags,
                           n.date, CATEGORY_LABELS.get(n.category, "")]).lower()
        out.append(
            f'          <li class="note-row" data-category="{n.category}" '
            f'data-tags="{e("|".join(n.tags))}" data-search="{e(search)}">'
            f'<time datetime="{n.date}">{n.date[5:]}</time>{badge(n.category)}'
            f'<a href="notes/{n.dir}/index.html">{e(n.title)}</a></li>'
        )
    if month:
        out += ["        </ul>", "      </div>"]
    out.append("    </section>")
    return "\n".join(out)


def render_all() -> dict[Path, str]:
    notes = load_notes()
    out = {n.path: render_note(n, notes) for n in notes}
    index = ROOT / "index.html"
    src = index.read_text(encoding="utf-8")
    src = put(src, "filters", filters_block(notes), r"$^", "after")
    src = put(src, "list", list_block(notes), r"$^", "after")
    out[index] = src
    return out


def stale_files() -> list[Path]:
    return [p for p, s in render_all().items() if p.read_text(encoding="utf-8") != s]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="書き換えず、差分があれば失敗する")
    args = ap.parse_args()
    changed = 0
    for path, new in render_all().items():
        if path.read_text(encoding="utf-8") == new:
            continue
        changed += 1
        if args.check:
            print(f"生成結果が古いです: {path.relative_to(ROOT)}")
        else:
            path.write_text(new, encoding="utf-8")
    if args.check:
        if changed:
            print("python3 tools/build.py を実行してコミットしてください。")
        return 1 if changed else 0
    print(f"{changed} ファイルを更新しました。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
