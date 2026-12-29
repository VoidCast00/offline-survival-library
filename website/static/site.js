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
    var menu = document.querySelector('.menu details'), show = [], i, list;
    function draw(d) { return '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="' + d + '"/></svg>'; }
    function round(box, click, label) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'theme';
      show.push(function () { var x = label(); b.innerHTML = x[0]; b.title = x[1]; b.setAttribute('aria-label', x[1]); });
      b.onclick = function () { click(); redraw(); };
      box.appendChild(b);
    }
    function redraw() { for (var k = 0; k < show.length; k++) show[k](); }
    function keep(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
    function themes(into) {                                // two round buttons at the end of the menu
      var box = document.createElement('div');
      box.className = 'themes';
      round(box, function () {
        var c = blue() ? 'green' : 'blue';
        root.setAttribute('data-colors', c);
        keep(colors, c);
      }, function () { return ['<span class="dots" aria-hidden="true"><i></i><i></i><i></i><i></i></span>', blue() ? 'Change to green colours' : 'Change to blue colours']; });
      round(box, function () {
        var t = dark() ? 'light' : 'dark';
        root.setAttribute('data-theme', t);
        keep(key, t);
      }, function () { return dark() ? [draw(sun), 'Light screen'] : [draw(moon), 'Dark screen']; });
      into.appendChild(box);
    }
    list = document.querySelectorAll('.panel, .rail');     // CSS shows one of the two
    for (i = 0; i < list.length; i++) themes(list[i]);
    redraw();
    if (menu) {                                            // a tap beside the menu closes it without this file too
      document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && menu.open) { menu.open = false; menu.querySelector('summary').focus(); }
      });
      window.addEventListener('pagehide', function () { menu.open = false; });
    }
    // the answer of the AI: fetch the changing part again until it is finished
    (function again(wait) {
      var box = document.getElementById('job');
      if (!box) return;
      setTimeout(function () {
        var x = new XMLHttpRequest();
        x.open('GET', location.pathname + '?part=1');
        x.timeout = 15000;
        x.onload = function () {
          if (x.status !== 200 || !x.responseText) { location.reload(); return; }
          var open = window.innerHeight + window.pageYOffset > document.body.offsetHeight - 40 && box.offsetHeight < window.innerHeight * 0.6;
          box.outerHTML = x.responseText;                 // made and escaped by our own server
          if (!document.getElementById('job')) {
            var s = document.querySelector('.box .stop'), a = document.querySelector('.box .ask');
            if (s) s.hidden = true;
            if (a) a.hidden = false;
          } else if (open) window.scrollTo(0, document.body.offsetHeight);
          again(1200);
        };
        x.onerror = x.ontimeout = function () { again(4000); };
        x.send();
      }, wait);
    })(700);
    (function () {                                         // a computer: Enter sends, Shift+Enter is a new line
      var q = document.getElementById('question'), said = document.querySelectorAll('.said .you'), sent = false;
      if (said.length > 1 && !location.hash) said[said.length - 1].scrollIntoView();
      if (!q) return;
      q.form.addEventListener('submit', function (e) { if (sent) e.preventDefault(); sent = true; });
      window.addEventListener('pageshow', function () { sent = false; });
      if (window.matchMedia && matchMedia('(pointer:fine)').matches) q.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && q.form.requestSubmit) { e.preventDefault(); q.form.requestSubmit(); }
      });
    })();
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
