/* Menu bar dropdown — CLICK/TAP se khulega (hover par nahi).
   Pehle dropdown sirf :hover/:focus-within se khulta tha; mobile par
   hover hota nahi aur iOS tap par button focus bhi nahi leta, isliye
   Boss ke phone par click karne se kuch nahi hota tha. */
(function () {
  function closeAll(except) {
    document.querySelectorAll('.dash-menu.open').forEach(function (m) {
      if (m === except) return;
      m.classList.remove('open');
      var b = m.querySelector('button');
      if (b) b.setAttribute('aria-expanded', 'false');
    });
  }
  function place(menu) {
    /* Mobile par dropdown fixed hai (menubar side-scroll hota hai,
       absolute dropdown kat jata). Button ke neeche chipka do. */
    var dd = menu.querySelector('.dash-dropdown');
    if (!dd) return;
    if (window.innerWidth <= 640) {
      var r = menu.querySelector('button').getBoundingClientRect();
      dd.style.top = (r.bottom + 6) + 'px';
    } else {
      dd.style.top = '';
    }
  }
  document.querySelectorAll('.dash-menu > button').forEach(function (btn) {
    btn.setAttribute('aria-haspopup', 'true');
    btn.setAttribute('aria-expanded', 'false');
    btn.addEventListener('click', function (e) {
      e.stopPropagation();
      var menu = btn.parentElement;
      var wasOpen = menu.classList.contains('open');
      closeAll(menu);
      menu.classList.toggle('open', !wasOpen);
      btn.setAttribute('aria-expanded', String(!wasOpen));
      if (!wasOpen) place(menu);
    });
  });
  document.addEventListener('click', function (e) {
    if (!e.target.closest('.dash-menu')) closeAll(null);
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') closeAll(null);
  });
  window.addEventListener('resize', function () { closeAll(null); });
})();
