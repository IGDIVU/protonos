// GoFrugal-style F-keys for master screens.
// F3 New, F4 Edit, F5 View, F6 Save, F7 Clear, F10 Delete, F12 Close,
// F2 = pehle dropdown par focus. Browser jo allow kare wahi chalta hai.
(function () {
  // Tabs
  var tabs = document.querySelectorAll('.master-tab');
  tabs.forEach(function (btn) {
    btn.addEventListener('click', function () {
      tabs.forEach(function (b) { b.classList.remove('active'); });
      btn.classList.add('active');
      document.querySelectorAll('.master-tab-panel[data-panel]').forEach(function (p) {
        p.hidden = p.dataset.panel !== btn.dataset.tab;
      });
    });
  });

  function clickLink(text) {
    var links = document.querySelectorAll('a,button');
    for (var i = 0; i < links.length; i++) {
      if (links[i].textContent.indexOf(text) !== -1) { links[i].click(); return true; }
    }
    return false;
  }

  document.addEventListener('keydown', function (e) {
    var path = window.location.pathname;
    var m = path.match(/^\/masters-pro\/([a-z_]+)(\/(\d+))?(\/(new|edit))?/);
    if (!m) return;
    var kind = m[1], rid = m[3];
    var key = e.key;
    if (['F2','F3','F4','F5','F6','F7','F10','F12'].indexOf(key) === -1) return;
    e.preventDefault();
    if (key === 'F2') {
      var sel = document.querySelector('.master-tab-panel:not([hidden]) select, select');
      if (sel) sel.focus();
    } else if (key === 'F3') {
      window.location = '/masters-pro/' + kind + '/new';
    } else if (key === 'F4' && rid) {
      window.location = '/masters-pro/' + kind + '/' + rid + '/edit';
    } else if (key === 'F5' && rid) {
      window.location = '/masters-pro/' + kind + '/' + rid;
    } else if (key === 'F6') {
      var form = document.getElementById('masterForm');
      if (form) form.requestSubmit();
    } else if (key === 'F7') {
      var f2 = document.getElementById('masterForm');
      if (f2) f2.reset();
    } else if (key === 'F10') {
      clickLink('Delete (F10)');
    } else if (key === 'F12') {
      window.location = '/masters-pro/' + kind;
    }
  });
})();
