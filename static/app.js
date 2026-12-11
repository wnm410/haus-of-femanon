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

// A short, user-initiated rendition of the public-domain Jingle Bells melody.
let holidayAudio = null;
let holidayTimer = null;
const musicButton = document.getElementById('music-toggle');
function stopHolidaySong() {
  if (holidayAudio) { holidayAudio.close(); holidayAudio = null; }
  clearTimeout(holidayTimer);
  musicButton.textContent = '▶';
  musicButton.setAttribute('aria-pressed', 'false');
  musicButton.setAttribute('aria-label', 'Play Jingle Bells');
  document.getElementById('music-status').textContent = 'Press play for some extremely 2005 holiday spirit.';
  musicButton.closest('.music-player').classList.remove('playing');
}
musicButton?.addEventListener('click', async () => {
  if (holidayAudio) { stopHolidaySong(); return; }
  const Audio = window.AudioContext || window.webkitAudioContext;
  if (!Audio) { document.getElementById('music-status').textContent = 'Your browser does not support the tiny computer orchestra.'; return; }
  holidayAudio = new Audio();
  await holidayAudio.resume();
  const notes = [[659,.3],[659,.3],[659,.6],[659,.3],[659,.3],[659,.6],[659,.3],[784,.3],[523,.45],[587,.15],[659,.9],[698,.3],[698,.3],[698,.45],[698,.15],[698,.3],[659,.3],[659,.3],[659,.15],[659,.15],[659,.3],[587,.3],[587,.3],[659,.3],[587,.6],[784,.6]];
  let at = holidayAudio.currentTime;
  for (const [frequency, duration] of notes) {
    const oscillator = holidayAudio.createOscillator();
    const gain = holidayAudio.createGain();
    oscillator.type = 'triangle'; oscillator.frequency.value = frequency;
    gain.gain.setValueAtTime(0, at); gain.gain.linearRampToValueAtTime(.065, at + .015); gain.gain.exponentialRampToValueAtTime(.001, at + duration * .88);
    oscillator.connect(gain); gain.connect(holidayAudio.destination); oscillator.start(at); oscillator.stop(at + duration);
    at += duration;
  }
  musicButton.textContent = '■'; musicButton.setAttribute('aria-pressed', 'true'); musicButton.setAttribute('aria-label', 'Stop Jingle Bells');
  musicButton.closest('.music-player').classList.add('playing');
  document.getElementById('music-status').textContent = 'Now playing: festive dial-up nostalgia. Click stop to mute.';
  holidayTimer = setTimeout(stopHolidaySong, (at - holidayAudio.currentTime) * 1000 + 150);
});
