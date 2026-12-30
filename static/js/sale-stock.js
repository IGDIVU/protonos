// Direct Sale / Billing: item chunte hi live stock, qty par bacha stock,
// stock se zyada ho to laal warning + confirm box. Item search filter bhi.
function saleLineRefresh(row) {
  var sel = row.querySelector('.item-select') || row.querySelector('[name=item_id]');
  var qtyInput = row.querySelector('[name=qty]');
  var box = row.querySelector('.live-stock');
  if (!sel || !box) return false;
  var opt = sel.selectedOptions && sel.selectedOptions[0];
  if (!opt || !opt.value) { box.textContent = ''; box.className = 'live-stock'; return false; }
  var stock = parseFloat(opt.dataset.stock || '0');
  var unit = opt.dataset.unit || '';
  var qty = parseFloat(qtyInput && qtyInput.value) || 0;
  var left = stock - qty;
  var over = qty > stock;
  box.className = 'live-stock' + (over ? ' over' : (left <= 0 && qty > 0 ? ' low' : ' ok'));
  box.textContent = 'Stock: ' + stock + ' ' + unit +
    (qty > 0 ? ' · Sale ke baad: ' + left + ' ' + unit : '') +
    (over ? ' ⚠️ Stock se zyada hai!' : '');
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
    });
    var badge = clone.querySelector('.live-stock');
    if (!badge) {
      badge = document.createElement('div');
      badge.className = 'live-stock';
      clone.appendChild(badge);
    }
    lines.appendChild(clone);
  }
  refreshSale();
}
document.addEventListener('change', function (e) {
  if (e.target.name === 'item_id') {
    var row = e.target.closest('.sale-line, .retail-line');
    var opt = e.target.selectedOptions && e.target.selectedOptions[0];
    if (row && opt) {
      var rate = row.querySelector('[name=rate]');
      var tax = row.querySelector('[name=tax_percent]');
      if (rate && opt.dataset.rate !== undefined) rate.value = opt.dataset.rate || 0;
      if (tax && opt.dataset.tax !== undefined) tax.value = opt.dataset.tax || 0;
    }
  }
  refreshSale();
});
document.addEventListener('input', function (e) {
  if (['qty', 'rate', 'discount_percent', 'tax_percent'].indexOf(e.target.name) >= 0) {
    refreshSale();
  }
  if (e.target.id === 'itemSearch') {
    var q = e.target.value.trim().toLowerCase();
    document.querySelectorAll('.item-select option').forEach(function (opt) {
      if (!opt.value) return;
      opt.hidden = q && (opt.dataset.name || opt.textContent.toLowerCase()).indexOf(q) < 0;
    });
  }
});
document.addEventListener('DOMContentLoaded', function () {
  if (document.getElementById('lines') &&
      !document.querySelector('#lines .sale-line, #lines .retail-line')) {
    addLine();
  }
  refreshSale();
});
