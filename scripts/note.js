// 記事ページの補助。コードのコピー、見出しへのリンク、情報が古いときの注意。
// JS が動かなくても本文はそのまま読める。
(function () {
  const article = document.querySelector('article');
  if (!article) return;

  function copy(text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    const area = document.createElement('textarea');
    area.value = text;
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand('copy');
    area.remove();
    return ok ? Promise.resolve() : Promise.reject(new Error('copy failed'));
  }

  function button(label, className, text) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = className;
    b.textContent = label;
    b.addEventListener('click', () => {
      copy(text()).then(
        () => { b.textContent = 'コピーしました'; },
        () => { b.textContent = '失敗しました'; }
      ).finally(() => setTimeout(() => { b.textContent = label; }, 1500));
    });
    return b;
  }

  article.querySelectorAll('pre').forEach((pre) => {
    const wrap = document.createElement('div');
    wrap.className = 'code-block';
    pre.before(wrap);
    wrap.append(pre, button('コピー', 'code-block__copy', () => (pre.querySelector('code') || pre).textContent));
  });

  article.querySelectorAll('h2[id], h3[id]').forEach((h) => {
    const a = document.createElement('a');
    a.className = 'heading-anchor';
    a.href = '#' + h.id;
    a.textContent = '#';
    a.setAttribute('aria-label', 'この見出しへのリンク');
    h.append(' ', a);
  });

  // 「3行でわかる」はメモへの貼り付け用に、題名と URL 付きでまとめてコピーできる
  const summary = article.querySelector('.note-summary');
  if (summary) {
    summary.append(button('要点をコピー', 'note-summary__copy', () => {
      const title = article.querySelector('h1').textContent.trim();
      const points = Array.from(summary.querySelectorAll('li'), (li) => '- ' + li.textContent.trim());
      const url = location.protocol.startsWith('http') ? '\n' + location.href.split('#')[0] : '';
      return [title, ...points].join('\n') + url;
    }));
  }

  const meta = article.querySelector('.note-meta[data-asof]');
  if (meta) {
    const days = Math.floor((Date.now() - new Date(meta.dataset.asof + 'T00:00:00+09:00')) / 86400000);
    if (days > Number(meta.dataset.staleDays)) {
      const p = document.createElement('p');
      p.className = 'stale-notice';
      p.setAttribute('role', 'note');
      p.textContent = '情報の時点から' + days + '日たっています。仕様や料金は一次情報で確認してください。';
      meta.after(p);
    }
  }
})();
