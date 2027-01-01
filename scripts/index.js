// ノート一覧の絞り込み。カテゴリ、タグ、キーワードの AND で絞る。
// 状態は ?cat= ?tag= ?q= に載せるので、絞り込んだ結果をそのまま再訪できる。
// 依存なし。JS が動かなくても一覧は全件見える。
(function () {
  const chips = Array.from(document.querySelectorAll('.category-filter__chip'));
  const tagChips = Array.from(document.querySelectorAll('.tag-filter__chip'));
  const rows = Array.from(document.querySelectorAll('.note-row'));
  const months = Array.from(document.querySelectorAll('.archive__month'));
  const recent = document.querySelector('.recent');
  const archiveHeading = document.querySelector('#archive-heading');
  const empty = document.querySelector('.note-list__empty');
  const input = document.querySelector('.note-search__input');
  const status = document.querySelector('.note-list__status');
  const toolbar = document.querySelector('.category-filter');
  if (!chips.length || !rows.length) return;

  let category = 'all';
  let tag = '';
  let query = '';

  // file:// では history 操作が例外を投げることがある。絞り込み自体は動かす。
  function syncUrl(replace) {
    try {
      const url = new URL(window.location.href);
      for (const [key, value] of [['cat', category === 'all' ? '' : category], ['tag', tag], ['q', query]]) {
        if (value) url.searchParams.set(key, value);
        else url.searchParams.delete(key);
      }
      history[replace ? 'replaceState' : 'pushState'](null, '', url);
    } catch (e) { /* URL に状態を残せないだけ */ }
  }

  function readUrl() {
    const params = new URLSearchParams(window.location.search);
    const cat = params.get('cat');
    category = chips.some((c) => c.dataset.filter === cat) ? cat : 'all';
    tag = params.get('tag') || '';
    query = params.get('q') || '';
  }

  function apply() {
    // 空白で区切った語は、すべて含むものだけを残す
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    const filtering = category !== 'all' || tag || words.length;
    let visible = 0;
    rows.forEach((row) => {
      const match =
        (category === 'all' || row.dataset.category === category) &&
        (!tag || row.dataset.tags.split('|').includes(tag)) &&
        words.every((w) => row.dataset.search.includes(w));
      row.hidden = !match;
      if (match) visible++;
    });
    months.forEach((m) => { m.hidden = !m.querySelector('.note-row:not([hidden])'); });
    recent.hidden = Boolean(filtering);
    archiveHeading.textContent = filtering ? '絞り込み結果' : 'すべてのノート';

    chips.forEach((chip) => {
      const on = chip.dataset.filter === category;
      chip.setAttribute('aria-pressed', on ? 'true' : 'false');
      chip.tabIndex = on ? 0 : -1; // Tab は選択中のチップだけ、移動は矢印キー
    });
    tagChips.forEach((chip) => {
      chip.setAttribute('aria-pressed', chip.dataset.tag === tag ? 'true' : 'false');
    });

    empty.hidden = visible !== 0;
    if (input.value !== query) input.value = query;
    status.textContent = filtering
      ? visible + ' 件表示中（全 ' + rows.length + ' 件）' + (tag ? ' タグ: #' + tag : '')
      : '';
  }

  function update(replace) { apply(); syncUrl(replace); }

  chips.forEach((chip) => chip.addEventListener('click', () => {
    category = chip.dataset.filter;
    if (category === 'all') { tag = ''; query = ''; } // 「すべて」は全解除
    update(false);
  }));
  tagChips.forEach((chip) => chip.addEventListener('click', () => {
    tag = chip.dataset.tag === tag ? '' : chip.dataset.tag;
    update(false);
  }));
  input.addEventListener('input', () => { query = input.value; update(true); });

  toolbar.addEventListener('keydown', (event) => {
    const current = chips.indexOf(document.activeElement);
    if (current < 0) return;
    const next = {
      ArrowRight: current + 1, ArrowDown: current + 1,
      ArrowLeft: current - 1, ArrowUp: current - 1,
      Home: 0, End: chips.length - 1,
    }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const target = chips[(next + chips.length) % chips.length];
    chips[current].tabIndex = -1;
    target.tabIndex = 0;
    target.focus();
  });

  window.addEventListener('popstate', () => { readUrl(); apply(); });
  readUrl();
  apply();
})();
