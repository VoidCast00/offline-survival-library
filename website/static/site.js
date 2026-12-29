/* Small extras. The site works without this file. */
(function () {
  var root = document.documentElement, key = 'library-theme', colors = 'library-colors', saved = null,
    moon = 'M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z', sun = 'M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0zM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4';
  try { saved = localStorage.getItem(key); } catch (e) {}
  if (saved === 'dark' || saved === 'light') root.setAttribute('data-theme', saved);
  try { if (localStorage.getItem(colors) === 'blue') root.setAttribute('data-colors', 'blue'); } catch (e) {}
  root.className += ' js';
  function blue() { return root.getAttribute('data-colors') === 'blue'; }
  function dark() {
    var t = root.getAttribute('data-theme');
    return t ? t === 'dark' : !!(window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches);
  }
  document.addEventListener('DOMContentLoaded', function () {
    var li = document.createElement('li'), nav = document.querySelector('.top ul'), menu = document.querySelector('.menu details'), i, list;
    function draw(d) { return '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>'; }
    function round(click, label) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'theme';
      function show() { var x = label(); b.innerHTML = x[0]; b.title = x[1]; b.setAttribute('aria-label', x[1]); }
      b.onclick = function () { click(); show(); };
      show();
      li.appendChild(b);
    }
    function keep(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
    li.className = 'themes';
    round(function () {
      var c = blue() ? 'green' : 'blue';
      root.setAttribute('data-colors', c);
      keep(colors, c);
    }, function () { return ['<span class="dots" aria-hidden="true"><i></i><i></i><i></i><i></i></span>', blue() ? 'Change to green colours' : 'Change to blue colours']; });
    round(function () {
      var t = dark() ? 'light' : 'dark';
      root.setAttribute('data-theme', t);
      keep(key, t);
    }, function () { return dark() ? [draw(sun), 'Light screen'] : [draw(moon), 'Dark screen']; });
    if (nav) nav.appendChild(li);
    if (menu) {                                            // a tap beside the menu closes it without this file too
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && menu.open) { menu.open = false; menu.querySelector('summary').focus(); }
      });
      window.addEventListener('pagehide', function () { menu.open = false; });
    }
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
    // the search page: fetch the archives one group after the other, so the server is never flooded
    (function next() {
      var box = document.querySelector('.group-hits[data-from]'), x;
      if (!box) return;
      function put(s) {
        if (s) box.outerHTML = s;                         // made and escaped by our own server
        else {
          box.removeAttribute('data-from');
          box.querySelector('.note').className = 'note';
          box.querySelector('.note').innerHTML = 'No answer. Reload the page to try again, or <a href="/status">see what works</a>.';
        }
        next();
      }
      x = new XMLHttpRequest();
      x.open('GET', box.getAttribute('data-from'));
      x.timeout = 40000;
      x.onload = function () { put(x.status === 200 && x.responseText); };
      x.onerror = x.ontimeout = function () { put(''); };
      x.send();
    })();
    list = document.querySelectorAll('[data-print]');
    for (i = 0; i < list.length; i++) {
      list[i].hidden = false;
      list[i].onclick = function () { window.print(); };
    }
  });
})();
