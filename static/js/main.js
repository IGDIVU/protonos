let currentDept = null;

function today() {
  const d = new Date();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${m}-${day}`;
}

document.querySelectorAll('.dept-tab').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.dept-tab').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentDept = btn.dataset.dept;
    loadIndents();
  });
});

const firstTab = document.querySelector('.dept-tab');
if (firstTab) firstTab.click();

function loadIndents() {
  fetch(`/api/indents?dept=${currentDept}&date=${today()}`)
    .then(r => r.json())
    .then(data => renderIndents(data.indents || []));
}

function renderIndents(rows) {
  const el = document.getElementById('deptContent');
  let html = `<h3>Date: ${today()}</h3>`;
  if (!rows.length) {
    html += `<p class="empty">No indent today.</p>`;
  } else {
    html += `<ul class="indent-list">`;
    rows.forEach(r => {
      html += `<li onclick="location.href='/indent/${r.id}'">
        <b>${r.indent_type}</b>
        <span class="status ${r.status.toLowerCase()}">${r.status}</span>
        <small>by ${r.created_by_name}</small>
      </li>`;
    });
    html += `</ul>`;
  }
  el.innerHTML = html;
}

document.getElementById('newIndentBtn').addEventListener('click', () => {
  if (!currentDept) return alert('Please select a department first.');
  location.href = `/indent/new?dept=${currentDept}&type=VEG`;
});
