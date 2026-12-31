// PortionOS public site — halka vanilla JS (koi library nahi).
(function () {
  var btn = document.querySelector('[data-menu-btn]');
  var nav = document.getElementById('pubNav');
  if (btn && nav) {
    btn.addEventListener('click', function () {
      var open = nav.classList.toggle('open');
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }
  // Scroll reveal — AOS ki jagah ~15 line IntersectionObserver
  var items = document.querySelectorAll('.reveal');
  if ('IntersectionObserver' in window && items.length) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); }
      });
    }, { threshold: 0.12 });
    items.forEach(function (el) { io.observe(el); });
  } else {
    items.forEach(function (el) { el.classList.add('in'); });
  }
  // Cookie note — sirf zaroori cookies, ek baar dikhao
  var note = document.getElementById('cookieNote');
  try {
    if (note && !localStorage.getItem('portionos-cookie-ok')) note.hidden = false;
  } catch (e) { /* private mode */ }
  var ok = document.querySelector('[data-cookie-ok]');
  if (ok && note) ok.addEventListener('click', function () {
    note.hidden = true;
    try { localStorage.setItem('portionos-cookie-ok', '1'); } catch (e) {}
  });
  // Offline state — connection jaye to saaf batao
  window.addEventListener('offline', function () {
    var bar = document.createElement('div');
    bar.id = 'offlineBar';
    bar.textContent = 'You are offline — the page will work again when the connection returns.';
    bar.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:300;' +
      'background:#991b1b;color:#fff;text-align:center;padding:.6rem;font-weight:700';
    document.body.appendChild(bar);
  });
  window.addEventListener('online', function () {
    var bar = document.getElementById('offlineBar');
    if (bar) bar.remove();
  });
})();
