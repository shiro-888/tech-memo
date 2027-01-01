# AGENTS.md

このリポジトリは技術ノートを公開する静的サイトです。Claude Code を含む
すべての作業者（人間・AIエージェント）は、以下のルールを厳守してください。

## 公開前の必須チェック（Claude Code も厳守）

- 個人情報（氏名・勤務先固有情報・家族構成・住所・連絡先等）を記載しない。
- 勤務先の社内システム名・プロジェクト名・同僚名・未公開の業務情報を記載しない。
- 引用は出典を明記したうえで 15 語以内に収める。
- 参考 URL は実在を確認してから記載する（推測で URL を書かない）。
- 未完成の記事は `notes/_drafts/` に置き、`index.html` からリンクしない。
- 認証情報・APIキー・秘密鍵・`.env` の実値を絶対にコミットしない
  （pre-commit + gitleaks が一次防御。詳細は README 参照）。
- コード例は実行・動作を確認してから掲載する。

## ディレクトリ構成

```
.
├── index.html              # トップページ（公開済みノートの一覧）
├── styles/
│   └── site.css            # サイト共通スタイル
├── scripts/
│   ├── index.js            # 一覧の絞り込み
│   ├── note.js             # コピーボタン・見出しリンク・古い情報の注意
│   └── prism.js            # コードの色分け（PrismJS 1.30.0, MIT）
├── notes/
│   ├── template/
│   │   └── index.html      # 新規ノートのテンプレート
│   ├── _drafts/            # 未完成の下書き（index.html からリンクしない）
│   │   └── <slug>.html     # 下書きは <slug>.html を直置き（2 階層下）
│   └── <公開日-スラッグ>/    # 公開済みノート（例: 2026-06-28-foo/）
│       └── index.html
├── tools/
│   ├── build.py            # 記事メタから一覧と記事の定型部分を生成
│   ├── check_consistency.py # メタの不足と生成し忘れを検査（CI で実行）
│   └── extract_article_text.py # 記事 HTML の本文を抽出（yomiyasu のリンター用の前処理）
├── AGENTS.md               # このファイル
├── README.md
├── .pre-commit-config.yaml # ガードレール（gitleaks 等）
├── .gitleaks.toml
└── .gitignore
```

> **生成する部分は手で直さない**: 手で書くのは記事本文と `<meta name="article:*">` だけ。
> `index.html` の一覧と、記事の日付行・3行でわかる欄・目次・関連記事は
> `python3 tools/build.py` が `<!-- gen:… -->` の間に書き出す。メタや見出しを直したら
> 必ず実行する。忘れると `tools/check_consistency.py`（CI の `guardrails` ジョブ）が落ちる。

## 新しいノートを追加する手順

下書きから公開まで **1本の PR**（ブランチ `claude/note-<slug>`）で行う。
下書き段階は Draft PR としてレビューし、公開コミットを同じ PR に追加してから
Ready for review に切り替え、マージ＝公開とする。

1. ブランチ `claude/note-<slug>` を main から作成する。
2. `notes/_drafts/<slug>.html` を `notes/template/index.html` を元に作成する。
   執筆中はここに置き、`index.html` からはリンクしない。
3. **メタデータを記入する**: `article:category`（`agent|model|aiops|web|security|tools|design|infra|misc`）、`article:summary`（80〜120文字）、`article:tags`（既存のタグを優先し3〜4個）、`article:verification`（`tested|partial|research`。実際にやった範囲だけを書く）、`article:usecase`、`article:point`（3つ）。任意で `article:series` / `article:series-order` / `article:asof` / `article:updated`。`.note-meta` のバッジもカテゴリに揃える。
4. push して base `main` の **Draft PR** を作成し、この PR 上で内容をレビューする
   （この段階ではマージしない。修正は同じブランチにコミットする）。
5. 上記「公開前の必須チェック」をすべて確認する。
6. レビューが済んだら、同じブランチ上で `notes/<公開日-スラッグ>/index.html`
   （例: `notes/2026-06-28-slug/index.html`）へ移動する。下書き・公開とも 2 階層下なので相対パス（`../../`）の修正は不要。
7. `python3 tools/build.py` を実行し、一覧と記事の定型部分を生成する。
8. 公開コミットを push し、PR を Draft から Ready for review に切り替える。
   マージ＝公開（`main` への直接 push は避け、PR 経由で公開する）。

## カテゴリ / 図解の方針

- **カテゴリ**: `agent`（AIエージェント・開発支援）/ `model`（AIモデル・基礎技術）/ `aiops`（AI運用・活用）/ `web` / `security` / `tools` / `design` / `infra` / `misc`。定義は `tools/build.py` の `CATEGORY_LABELS` と `styles/site.css` の `--cat-*`・`.badge--*`。増やすときは両方を直す。
- **テーブル**: 基本のスタイルは `styles/site.css` の `article table` にあるので個別 CSS は不要。
  幅の広い表は `<div class="table-wrap">` で包むと、狭い画面で表だけ横スクロールする。
  `article table` に `display` は指定していない（指定すると `table-layout: fixed` を
  使っている既存記事が壊れるため）。
- **図解**: 仕組み・関係・流れの説明には**インラインSVG**を第一選択にする（`.diagram` クラス、`currentColor`・`var(--color-*)` でテーマ追従、外部依存ゼロ）。フロー/シーケンス図など量が多い記事のみ Mermaid CDN を `<head>` で読み込む（テンプレのコメント参照）。
- **コード**: `<code class="language-xxx">` で言語を指定する。色分けは同梱の `scripts/prism.js` を使い、CDN は読み込まない。

### Claude Code コマンドでの自動化

上記の流れは Claude Code のスラッシュコマンドにまとめてある（`.claude/commands/`）。
下書きと公開で PR は分けず、**同じ PR** を Draft → Ready for review と進める。

- `/draft <トピック>` … トピックから下書き（`notes/_drafts/<slug>.html`）を起こし、レビュー用の **Draft PR** を作る（未公開・マージしない）。
- `/publish <slug>` … 下書きを `notes/<公開日-slug>/index.html` へ移動し、トップにリンクする公開コミットを**同じ PR に追加**して Ready for review に切り替える（マージ＝公開）。

## 文体ガイド（AI臭さを消す）

記事本文の文章スタイルは `writing-guide` スキル（`.claude/skills/writing-guide/SKILL.md`）に
まとめてある。下書き・推敲・公開前レビューでは必ずこのスキルを使う（Claude Code は
`Skill` ツールで `writing-guide` を起動、または `/writing-guide`）。要点は次の通り。

- 太字・ダッシュ（—、` - ` での区切り）の多用を避ける。ダッシュ区切りは使わない。
- 「〜することができます」「〜を活用する」「〜についてご紹介します」など AI 頻出の
  冗長・定型表現を避け、素直で具体的な動詞にする。
- 体言止めの連続、均等に網羅的なリスト、機械的な「まとめ」セクションを避ける。
- 箇条書きは階層1段までを目安にし、詰め込みすぎない。
- 実際に触った所感・つまずき・比喩など「その人にしか書けない要素」で人間味を出す
  （ただし「公開前の必須チェック」の範囲内で。個人情報・社内情報は書かない）。

書き上げたあとの推敲には `yomiyasu` スキル（`.claude/skills/yomiyasu/SKILL.md`）を使う。
`writing-guide` は内容と構成の方針、`yomiyasu` は意味を変えずに行う表現の推敲を受け持つ。
常体・敬体、見出しの形、箇条書きの量、比喩の扱いなど、両者で食い違いうる文体の細部は
`yomiyasu` の規則に従う。HTML 記事は `tools/extract_article_text.py` で本文を抽出して
リンター（`yomiyasu_lint.py`）にかける（手順は `.claude/commands/draft.md` を参照）。

出典: minorun365「あなたの技術ブログの『AI臭さ』を抜くスキル公開します」(Qiita)。
著者が公開・再利用を意図して共有したスキルを、参照先だけ本リポジトリ向けに調整して収録した。

## スタイル / 実装方針

- 素の静的 HTML / CSS / JS。依存を増やさない。生成は標準ライブラリのみの `tools/build.py` で行い、生成結果もコミットする。
- テンプレート・下書き（`notes/_drafts/<slug>.html`）・公開ノート
  （`notes/<slug>/index.html`）はいずれもルートから 2 階層下にあるため、
  CSS は一貫して `../../styles/site.css` を参照する（移動時のパス修正は不要）。
- 日本語で記述する。`<html lang="ja">` を維持する。
