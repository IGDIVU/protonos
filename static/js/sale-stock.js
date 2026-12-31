// Stock Transfer / Billing lines: item search se select karte hi live stock,
// qty par bacha stock, stock se zyada ho to laal warning + confirm box.
// Item picker shared hai (item-search.js) — hidden input par data-stock rehta hai.
function lineItemData(row) {
  var hidden = row.querySelector('input[name=item_id]');
  if (hidden && hidden.value) {
    return { stock: parseFloat(hidden.dataset.stock || '0'),
             unit: hidden.dataset.unit || '',
             rate: hidden.dataset.rate, tax: hidden.dataset.tax };
  }
  var sel = row.querySelector('select[name=item_id]');
  var opt = sel && sel.selectedOptions && sel.selectedOptions[0];
  if (opt && opt.value) {
    return { stock: parseFloat(opt.dataset.stock || '0'),
             unit: opt.dataset.unit || '',
             rate: opt.dataset.rate, tax: opt.dataset.tax };
  }
  return null;
}
function saleLineRefresh(row) {
  var qtyInput = row.querySelector('[name=qty]');
  var box = row.querySelector('.live-stock');
  if (!box) return false;
  var data = lineItemData(row);
  if (!data) { box.textContent = ''; box.className = 'live-stock'; return false; }
  var qty = parseFloat(qtyInput && qtyInput.value) || 0;
  var left = data.stock - qty;
  var over = qty > data.stock;
  box.className = 'live-stock' + (over ? ' over' : (left <= 0 && qty > 0 ? ' low' : ' ok'));
  box.textContent = 'Stock: ' + data.stock + ' ' + data.unit +
    (qty > 0 ? ' · Left after transfer: ' + left + ' ' + data.unit : '') +
    (over ? ' ⚠️ More than available stock!' : '');
  return over;
}
function refreshSale() {
  var anyOver = false, total = 0;
  document.querySelectorAll('.sale-line, .retail-line').forEach(function (row) {
    if (saleLineRefresh(row)) anyOver = true;
    var qty = parseFloat((row.querySelector('[name=qty]') || {}).value) || 0;
    var rate = parseFloat((row.querySelector('[name=rate]') || {}).value) || 0;
    var disc = parseFloat((row.querySelector('[name=discount_percent]') || {}).value) || 0;
    var tax = parseFloat((row.querySelector('[name=tax_percent]') || {}).value) || 0;
    var gross = qty * rate;
    total += gross - gross * disc / 100 + (gross - gross * disc / 100) * tax / 100;
  });
  var box = document.getElementById('overstockBox');
  if (box) {
    box.hidden = !anyOver;
    if (!anyOver) {
      var cb = box.querySelector('input[type=checkbox]');
      if (cb) cb.checked = false;
    }
  }
  var totalEl = document.getElementById('saleTotal');
  if (totalEl) totalEl.textContent = 'Total: ₹' + Math.round(total);
  return anyOver;
}
function addLine() {
  var tpl = document.getElementById('line-tpl');
  var lines = document.getElementById('lines');
  if (tpl && lines) {
    lines.appendChild(tpl.content.cloneNode(true));
  } else if (lines && lines.querySelector('.retail-line')) {
    var clone = lines.querySelector('.retail-line').cloneNode(true);
    clone.querySelectorAll('input').forEach(function (i) {
      i.value = i.name.endsWith('percent') ? '0' : '';
      if (i.name === 'item_id') i.removeAttribute('data-stock');
    });
    var picker = clone.querySelector('[data-item-picker]');
    if (picker) picker.removeAttribute('data-picker-ready');
    var badge = clone.querySelector('.live-stock');
    if (!badge) {
      badge = document.createElement('div');
      badge.className = 'live-stock';
      clone.appendChild(badge);
    }
    lines.appendChild(clone);
  }
  if (window.initItemPickers) window.initItemPickers(lines);
  refreshSale();
  var last = lines && lines.querySelector('.retail-line:last-child .item-search-input');
  if (last) last.focus();
}
document.addEventListener('change', function (e) {
  if (e.target.name === 'item_id') {
    var row = e.target.closest('.sale-line, .retail-line');
    var data = row && lineItemData(row);
    if (row && data) {
      var rate = row.querySelector('[name=rate]');
      var tax = row.querySelector('[name=tax_percent]');
      if (rate && data.rate !== undefined) rate.value = data.rate || 0;
      if (tax && data.tax !== undefined) tax.value = data.tax || 0;
    }
  }
  refreshSale();
});
document.addEventListener('input', function (e) {
  if (['qty', 'rate', 'discount_percent', 'tax_percent'].indexOf(e.target.name) >= 0) {
    refreshSale();
  }
});
document.addEventListener('DOMContentLoaded', function () {
  if (window.initItemPickers) window.initItemPickers();
  if (document.getElementById('lines') &&
      !document.querySelector('#lines .sale-line, #lines .retail-line')) {
    addLine();
  }
  refreshSale();
});
