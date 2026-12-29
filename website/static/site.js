/* Small extras. The site works without this file. */
(function () {
  var root = document.documentElement, key = 'library-theme', saved = null;
  try { saved = localStorage.getItem(key); } catch (e) {}
  if (saved === 'dark' || saved === 'light') root.setAttribute('data-theme', saved);
  root.className += ' js';
  function dark() {
    var t = root.getAttribute('data-theme');
    return t ? t === 'dark' : !!(window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches);
  }
  document.addEventListener('DOMContentLoaded', function () {
    var b = document.createElement('button'), i, list;
    b.type = 'button';
    b.className = 'theme';
    function label() { b.textContent = dark() ? 'Light' : 'Dark'; b.setAttribute('aria-label', dark() ? 'Light screen' : 'Dark screen'); }
    b.onclick = function () {
      var t = dark() ? 'light' : 'dark';
      root.setAttribute('data-theme', t);
      try { localStorage.setItem(key, t); } catch (e) {}
      label();
    };
    label();
    var nav = document.querySelector('.top ul'), li = document.createElement('li');
    li.className = 'themes';
    li.appendChild(b);
    if (nav) nav.appendChild(li);
    list = document.querySelectorAll('[data-print]');
    for (i = 0; i < list.length; i++) {
      list[i].hidden = false;
      list[i].onclick = function () { window.print(); };
    }
  });
})();
