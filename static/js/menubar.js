/* Menu bar dropdown — CLICK/TAP se khulega (hover par nahi).
   Pehle dropdown sirf :hover/:focus-within se khulta tha; mobile par
   hover hota nahi aur iOS tap par button focus bhi nahi leta, isliye
   Boss ke phone par click karne se kuch nahi hota tha.
   Portrait fix: dropdown ab button ke neeche absolute hai (fixed
   nahi — iPhone Safari mein side-scroll wale menubar ke andar fixed
   dropdown peeche kat/chhup jata tha, landscape mein khul jata tha).
   JS sirf itna karta hai ki dropdown screen se bahar na jaye. */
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
    /* Dropdown button ke neeche khulta hai; dayein taraf wala menu
       (Reports/Tools/Help) screen se bahar na jaye, isliye left
       utna hi peeche khiska do jitna bahar ja raha hai. */
    var dd = menu.querySelector('.dash-dropdown');
    if (!dd) return;
    dd.style.left = '0px';
    dd.style.top = '';
    var r = dd.getBoundingClientRect();
    var shift = 0;
    if (r.right > window.innerWidth - 8) {
      shift = r.right - (window.innerWidth - 8);
    }
    if (r.left - shift < 8) {
      shift = r.left - 8;
    }
    dd.style.left = (-shift) + 'px';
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
  /* Sirf chaudi badle (portrait<->landscape) tab band karo. iOS Safari
     mein scroll par URL bar chhupne se height badalti hai aur resize
     fire hota hai — uspar menu band ho jata tha. */
  var lastWidth = window.innerWidth;
  window.addEventListener('resize', function () {
    if (window.innerWidth !== lastWidth) {
      lastWidth = window.innerWidth;
      closeAll(null);
    }
  });
})();
