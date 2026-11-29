const filters=[...document.querySelectorAll('[data-filter]')];
function applyFilter(){
  const hash=location.hash.slice(1);
  const key=filters.some(a=>a.dataset.filter===hash)?hash:'all';
  for(const a of filters)a.setAttribute('aria-current',String(a.dataset.filter===key));
  for(const group of document.querySelectorAll('.group'))group.hidden=key!=='all'&&group.id!==key;
}
for(const a of filters)a.onclick=event=>{
  if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
  event.preventDefault(); if(location.hash!==a.hash)history.pushState(null,'',a.hash);
  applyFilter();
};
window.addEventListener('popstate',applyFilter);window.addEventListener('hashchange',applyFilter);applyFilter();
