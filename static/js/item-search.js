// Shared item search — har screen par ek jaisa tez search.
// Markup:
// <div class="item-picker" data-item-picker>
//   <input type="search" class="item-search-input" placeholder="Item search karo…">
//   <input type="hidden" name="item_id">
//   <div class="item-results" hidden></div>
// </div>
// Type karte hi /api/items/search se results (stock ke saath) aate hain,
// click / Enter se select, hidden input mein id + data-rate/tax/stock bhar jata hai.
(function () {
  var cache = {};

  function fetchItems(q) {
    if (cache[q]) return Promise.resolve(cache[q]);
    return fetch('/api/items/search?q=' + encodeURIComponent(q))
      .then(function (r) { return r.json(); })
      .then(function (d) { cache[q] = d.items || []; return cache[q]; })
      .catch(function () { return []; });
  }

  function initPicker(picker) {
    if (picker.dataset.pickerReady) return;
    picker.dataset.pickerReady = '1';
    var input = picker.querySelector('.item-search-input');
    var hidden = picker.querySelector('input[name=item_id]');
    var box = picker.querySelector('.item-results');
    if (!input || !hidden || !box) return;
    var timer = null, seq = 0, current = [];

    function close() { box.hidden = true; box.innerHTML = ''; current = []; }

    function pick(it) {
      hidden.value = it.id;
      hidden.dataset.rate = it.selling_price;
      hidden.dataset.purchase = it.purchase_price;
      hidden.dataset.tax = it.gst_percent;
      hidden.dataset.stock = it.stock;
      hidden.dataset.unit = it.unit || '';
      hidden.dataset.name = it.name;
      hidden.dataset.code = it.code || '';
      hidden.dataset.mrp = it.mrp || 0;
      hidden.dataset.hsn = it.hsn || '';
      input.value = it.name;
      close();
      hidden.dispatchEvent(new Event('change', { bubbles: true }));
      var row = picker.closest('.sale-line, .retail-line, tr');
      var qty = row && row.querySelector('[name=qty], .qty-input');
      if (qty) { qty.focus(); qty.select && qty.select(); }
    }

    function render(items) {
      current = items;
      if (!items.length) {
        box.innerHTML = '<div class="item-result-empty">Kuch nahi mila — naam check karo ya Item Master mein add karo</div>';
        box.hidden = false;
        return;
      }
      box.innerHTML = '';
      items.forEach(function (it) {
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'item-result';
        var stockCls = it.stock <= 0 ? 'stock-zero' : 'stock-ok';
        b.innerHTML = '<b></b><small></small><span class="' + stockCls + '"></span>';
        b.querySelector('b').textContent = it.name;
        b.querySelector('small').textContent =
          (it.category || '') + (it.code ? ' · ' + it.code : '') +
          ' · ₹' + it.selling_price;
        b.querySelector('span').textContent = 'Stock: ' + it.stock + ' ' + (it.unit || '');
        b.addEventListener('mousedown', function (e) { e.preventDefault(); pick(it); });
        box.appendChild(b);
      });
      box.hidden = false;
    }

    input.addEventListener('input', function () {
      hidden.value = '';
      var q = input.value.trim();
      clearTimeout(timer);
      if (!q) { close(); return; }
      var my = ++seq;
      timer = setTimeout(function () {
        fetchItems(q).then(function (items) {
          if (my === seq) render(items);
        });
      }, 180);
    });
    input.addEventListener('focus', function () {
      if (input.value.trim() && !hidden.value) {
        input.dispatchEvent(new Event('input'));
      }
    });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (current.length) pick(current[0]);
      } else if (e.key === 'Escape') {
        close();
      }
    });
    input.addEventListener('blur', function () { setTimeout(close, 150); });
  }

  window.initItemPickers = function (root) {
    (root || document).querySelectorAll('[data-item-picker]').forEach(initPicker);
  };
  window.searchItems = fetchItems;
  document.addEventListener('DOMContentLoaded', function () { window.initItemPickers(); });
})();
