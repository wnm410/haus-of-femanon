'use strict';
document.querySelectorAll('[data-confirm]').forEach(form => form.addEventListener('submit', e => { if (!confirm(form.dataset.confirm)) e.preventDefault(); }));
document.querySelectorAll('[data-copy]').forEach(button => button.addEventListener('click', async () => {
  const input = document.getElementById(button.dataset.copy);
  try { await navigator.clipboard.writeText(input.value); button.textContent = 'Copied! Keep it somewhere safe.'; }
  catch { input.focus(); input.select(); button.textContent = 'Select and copy the link above'; }
}));
document.querySelectorAll('[data-dialog]').forEach(button => button.addEventListener('click', () => document.getElementById(button.dataset.dialog).showModal()));
document.querySelectorAll('dialog').forEach(dialog => {
  dialog.querySelector('.dialog-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', e => { if (e.target === dialog) { const r = dialog.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) dialog.close(); } });
});
document.getElementById('year-filter')?.addEventListener('change', e => document.querySelectorAll('.archive-card').forEach(card => { card.hidden = e.target.value !== 'all' && card.dataset.year !== e.target.value; }));
document.getElementById('address-search')?.addEventListener('input', e => {
  let count = 0;
  document.querySelectorAll('[data-search]').forEach(row => { row.hidden = !row.dataset.search.includes(e.target.value.toLowerCase().trim()); if (!row.hidden) count++; });
  document.getElementById('no-results').hidden = count > 0;
});
document.querySelectorAll('form').forEach(form => form.addEventListener('submit', e => {
  if (e.defaultPrevented) return;
  const button = form.querySelector('button[type="submit"], button:not([type])');
  if (button) { button.disabled = true; button.textContent = 'One moment…'; }
}));
