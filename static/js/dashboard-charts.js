// Dashboard charts — Admin + Store dono par. Data #dashData JSON se aata hai.
(function () {
  var el = document.getElementById('dashData');
  if (!el) return;
  var d;
  try { d = JSON.parse(el.textContent); } catch (e) { return; }
  var labels = d.trend_labels || [], sale = d.trend_sale || [],
      pur = d.trend_purchase || [], cats = d.categories || [];
  function setup(id) {
    var c = document.getElementById(id);
    if (!c) return null;
    var r = c.getBoundingClientRect();
    c.width = r.width * 2; c.height = 360;
    var x = c.getContext('2d'); x.scale(2, 2);
    return [x, r.width, 180];
  }
  var t = setup('trendChart');
  if (t) {
    var x = t[0], W = t[1], H = t[2], pad = 28;
    var max = Math.max.apply(null, sale.concat(pur).concat([1]));
    x.strokeStyle = 'rgba(128,128,128,.35)';
    x.beginPath(); x.moveTo(pad, 8); x.lineTo(pad, H - 22);
    x.lineTo(W - 6, H - 22); x.stroke();
    x.fillStyle = 'rgba(128,128,128,.9)'; x.font = '10px sans-serif';
    x.fillText('₹' + Math.round(max), 2, 14);
    function line(data, color) {
      x.strokeStyle = color; x.lineWidth = 2.4; x.beginPath();
      data.forEach(function (v, i) {
        var px = pad + (W - pad - 12) * (data.length < 2 ? 0 : i / (data.length - 1));
        var py = H - 22 - (H - 38) * (v / max);
        i ? x.lineTo(px, py) : x.moveTo(px, py);
      });
      x.stroke();
      x.fillStyle = color;
      data.forEach(function (v, i) {
        var px = pad + (W - pad - 12) * (data.length < 2 ? 0 : i / (data.length - 1));
        var py = H - 22 - (H - 38) * (v / max);
        x.beginPath(); x.arc(px, py, 2.6, 0, 7); x.fill();
      });
    }
    line(sale, '#6366f1'); line(pur, '#f59e0b');
    labels.forEach(function (l, i) {
      if (i % 2 === 0) {
        x.fillStyle = 'rgba(128,128,128,.9)';
        x.fillText(l, pad + (W - pad - 12) *
          (labels.length < 2 ? 0 : i / (labels.length - 1)) - 12, H - 8);
      }
    });
  }
  var c2 = setup('catChart');
  if (c2) {
    var y = c2[0], W2 = c2[1];
    var colors = ['#6366f1', '#f59e0b', '#10b981', '#ef4444', '#06b6d4', '#a855f7'];
    var total = cats.reduce(function (a, c) { return a + c.amount; }, 0);
    var start = -Math.PI / 2, legend = '';
    if (total > 0) {
      cats.forEach(function (c, i) {
        var ang = Math.PI * 2 * c.amount / total;
        y.fillStyle = colors[i % 6];
        y.beginPath(); y.moveTo(W2 / 2, 88);
        y.arc(W2 / 2, 88, 72, start, start + ang);
        y.closePath(); y.fill(); start += ang;
        legend += '<span class="dot" style="background:' + colors[i % 6] +
          '"></span> ' + c.name + ' ₹' + Math.round(c.amount) + ' &nbsp; ';
      });
      y.globalCompositeOperation = 'destination-out';
      y.beginPath(); y.arc(W2 / 2, 88, 40, 0, 7); y.fill();
      y.globalCompositeOperation = 'source-over';
    } else {
      legend = 'Abhi category data nahi hai.';
    }
    var legendEl = document.getElementById('catLegend');
    if (legendEl) legendEl.innerHTML = legend;
  }
})();
