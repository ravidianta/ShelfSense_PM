// Shared helpers. Frontend teammate: restyle freely, keep the element ids used by each page.
async function api(path, opts) {
  const r = await fetch('/api' + path, opts);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}
function ago(iso) {
  const m = Math.round((Date.now() - new Date(iso)) / 60000);
  return m < 1 ? 'just now' : m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + ' h ago' : Math.round(m / 1440) + ' d ago';
}
const LABEL = { in_stock: 'In stock', low: 'Low stock', empty: 'Empty shelf', misplaced: 'Misplaced', unknown: 'Unknown' };
function layout(active, title) {
  const pages = [['index', 'Dashboard'], ['robot', 'Robot monitoring'], ['shelves', 'Shelf monitoring'], ['alerts', 'Alerts'], ['reports', 'Reports']];
  document.getElementById('nav').innerHTML = '<b>ShelfSense</b> | ' +
    pages.map(([p, t]) => `<a href="/${p}.html"${p === active ? ' style="font-weight:bold"' : ''}>${t}</a>`).join(' | ') +
    ' | <a href="/login.html">Sign out</a>';
  document.title = title + ' - ShelfSense';
}
