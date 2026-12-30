// Keyboard shortcuts (retail expansion). Alt+G = search prompt.
(function(){
  var routes={'s':'/billing/new','p':'/store/grn/new','l':'/store/stock/ledger','b':'/store/barcode'};
  var shiftRoutes={'i':'/masters/items','c':'/masters/customers','d':'/store/suppliers'};
  document.addEventListener('keydown',function(e){
    var tag=(e.target.tagName||'').toLowerCase();
    if(tag==='input'||tag==='textarea'||tag==='select')return;
    if(e.altKey&&e.key.toLowerCase()==='g'){e.preventDefault();
      var q=prompt('Search item / customer / supplier');if(!q)return;
      fetch('/api/search?q='+encodeURIComponent(q)).then(function(r){return r.json();})
      .then(function(d){var lines=[];
        (d.items||[]).forEach(function(i){lines.push('Item: '+i.name);});
        (d.customers||[]).forEach(function(c){lines.push('Customer: '+c.name);});
        (d.suppliers||[]).forEach(function(s){lines.push('Supplier: '+s.name);});
        alert(lines.length?lines.join('\n'):'Kuch nahi mila');});
      return;}
    if(!e.ctrlKey&&!e.metaKey)return;
    var k=e.key.toLowerCase();
    var url=e.shiftKey?shiftRoutes[k]:routes[k];
    if(url){e.preventDefault();window.location=url;}
  });
  // Dashboard favourites + recently viewed
  var box=document.getElementById('menuPrefs');
  if(box){fetch('/api/menu-prefs').then(function(r){return r.json();}).then(function(d){
    function fill(id,list,empty){var el=document.getElementById(id);if(!el)return;
      el.innerHTML=list&&list.length?list.map(function(m){
        return '<a href="'+m.url+'">'+m.label+'</a>';}).join(''):'<small>'+empty+'</small>';}
    fill('favList',d.favourites,'Koi favourite nahi — card par ☆ dabao');
    fill('recentList',d.recent,'Abhi kuch nahi khola');
  }).catch(function(){});}
  document.querySelectorAll('[data-fav]').forEach(function(btn){
    btn.addEventListener('click',function(ev){ev.preventDefault();ev.stopPropagation();
      fetch('/api/menu-prefs/favourite',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({label:btn.dataset.fav,url:btn.dataset.url})})
      .then(function(){window.location.reload();});});});
})();

// Dark/light toggle (har page par)
(function(){var t=localStorage.getItem('theme');if(t)document.documentElement.dataset.theme=t;
var b=document.createElement('button');b.className='theme-toggle';b.textContent='🌙 Dark';
b.onclick=function(){var cur=document.documentElement.dataset.theme==='dark'?'light':'dark';
document.documentElement.dataset.theme=cur;localStorage.setItem('theme',cur);
b.textContent=cur==='dark'?'☀️ Light':'🌙 Dark';};
document.body.appendChild(b);})();
