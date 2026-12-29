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
    // the answer of the AI: fetch the changing part again until it is finished
    (function again(wait) {
      var box = document.getElementById('job');
      if (!box || box.hasAttribute('data-over')) return;
      setTimeout(function () {
        var x = new XMLHttpRequest();
        x.open('GET', location.pathname + '?part=1');
        x.timeout = 15000;
        x.onload = function () {
          if (x.status !== 200) { location.reload(); return; }
          box.outerHTML = x.responseText;                 // made and escaped by our own server
          if (document.querySelector('#job[data-over]')) {
            var s = document.querySelector('.stop'), a = document.querySelector('.again'), b = document.querySelector('.again [name=before]');
            if (s) s.hidden = true;
            if (a) a.hidden = false;
            if (b) b.value = document.querySelector('.answer') ? location.pathname.split('/')[2] : '';
          }
          again(1200);
        };
        x.onerror = x.ontimeout = function () { again(4000); };
        x.send();
      }, wait);
    })(700);
    list = document.querySelectorAll('[data-print]');
    for (i = 0; i < list.length; i++) {
      list[i].hidden = false;
      list[i].onclick = function () { window.print(); };
    }
  });
})();
