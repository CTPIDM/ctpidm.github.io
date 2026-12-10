/* The Visitors — CTP Magazine UFOs & UAPs, newest first.
   Same feeds and same format as the Magazine's Visitors topic page:
   date · publisher · CLASS, title, thumb when the story has one,
   teaser, and "Read more at Publisher" to the original.
   Source: https://ctp-magazine.github.io/articles.json, topic
   "UFOs & UAPs (CTPcraft)". Title links to the original story;
   the full section lives on CTP Magazine. */
(function () {
  var list = document.getElementById('visitors-list');
  if (!list) return;
  var count = document.getElementById('visitors-count');
  var status = document.getElementById('visitors-status');
  var TOPIC = 'UFOs & UAPs (CTPcraft)';
  var CLASS = { full: 'FULL TEXT', abstract: 'ABSTRACT + LINK', excerpt: 'EXCERPT + LINK' };
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function fmtDate(iso) {
    try {
      var d = new Date(iso);
      return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
    } catch (e) { return iso || ''; }
  }
  fetch('https://ctp-magazine.github.io/articles.json')
    .then(function (r) { if (!r.ok) throw new Error('articles.json ' + r.status); return r.json(); })
    .then(function (all) {
      var items = all.filter(function (a) { return a.topic === TOPIC; });
      items.sort(function (a, b) { return new Date(b.date) - new Date(a.date); });
      if (count) count.textContent = items.length + ' stories';
      if (status) status.remove();
      if (!items.length) { list.innerHTML = '<p>No stories in this topic yet.</p>'; return; }
      list.innerHTML = items.map(function (a) {
        var cls = CLASS[a.terms] || String(a.terms || '').toUpperCase();
        var thumb = (a.image_usable && a.image)
          ? '<img class="topic-item-thumb" src="' + esc(a.image) + '" alt="" loading="lazy">'
          : '';
        var teaser = a.excerpt ? '<span class="topic-item-teaser">' + esc(a.excerpt) + '</span>' : '';
        return '<li class="topic-item">'
          + '<span class="topic-item-meta">' + esc(fmtDate(a.date)) + ' &middot; ' + esc(a.publisher || a.source || '') + ' &middot; <strong>' + esc(cls) + '</strong></span>'
          + '<a class="topic-item-title" href="' + esc(a.link) + '" target="_blank" rel="noopener">' + esc(a.title) + '</a>'
          + thumb + teaser
          + '<a class="topic-item-source" href="' + esc(a.link) + '" target="_blank" rel="noopener">Read more at ' + esc(a.publisher || a.source || '') + '</a>'
          + '</li>';
      }).join('');
    })
    .catch(function () {
      if (status) status.textContent = 'Could not load the latest stories from CTP Magazine just now — try the full section on CTP Magazine.';
    });
  var page = document.getElementById('visitors-page');
  if (page) {
    var btns = page.querySelectorAll('.topic-view-btn');
    btns.forEach(function (b) {
      b.addEventListener('click', function () {
        btns.forEach(function (x) { x.classList.remove('is-active'); });
        b.classList.add('is-active');
        page.classList.toggle('grid-view', b.getAttribute('data-view') === 'grid');
      });
    });
  }
})();
