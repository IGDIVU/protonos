// Dark/Light theme — har page par, choice yaad rahe (localStorage + cookie).
// Head mein load hota hai taaki page aadha dark aadha light na dikhe (FOUC nahi).
(function () {
  function saved() {
    try {
      var t = localStorage.getItem('theme');
      if (t === 'dark' || t === 'light') return t;
    } catch (e) {}
    var m = document.cookie.match(/(?:^|;\s*)theme=(dark|light)/);
    if (m) return m[1];
    return (window.matchMedia &&
            window.matchMedia('(prefers-color-scheme: dark)').matches)
      ? 'dark' : 'light';
  }
  function apply(theme) {
    document.documentElement.dataset.theme = theme;
    document.querySelectorAll('[data-theme-toggle]').forEach(function (b) {
      b.textContent = theme === 'dark' ? '☀️ Light' : '🌙 Dark';
      b.setAttribute('aria-label', theme === 'dark' ? 'Light mode' : 'Dark mode');
    });
  }
  function save(theme) {
    try { localStorage.setItem('theme', theme); } catch (e) {}
    document.cookie = 'theme=' + theme + ';path=/;max-age=31536000;SameSite=Lax';
  }
  apply(saved());
  document.addEventListener('DOMContentLoaded', function () {
    apply(document.documentElement.dataset.theme || saved());
    // Jahan topbar toggle nahi hai wahan floating button bana do
    if (!document.querySelector('[data-theme-toggle]')) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'theme-toggle';
      b.setAttribute('data-theme-toggle', '');
      document.body.appendChild(b);
      apply(document.documentElement.dataset.theme);
    }
    document.querySelectorAll('[data-theme-toggle]').forEach(function (b) {
      b.addEventListener('click', function () {
        var next = document.documentElement.dataset.theme === 'dark'
          ? 'light' : 'dark';
        apply(next); save(next);
      });
    });
  });
})();
