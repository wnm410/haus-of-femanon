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


const seasonControls = document.createElement('div');
seasonControls.className = 'season-controls';
seasonControls.setAttribute('aria-label', 'Christmas effects');
document.body.append(seasonControls);
const readPreference = key => { try { return localStorage.getItem(key); } catch { return null; } };
const savePreference = (key, value) => { try { localStorage.setItem(key, value); } catch {} };

// Decorative snow never intercepts clicks or enters the accessibility tree.
const snowCanvas = document.createElement('canvas');
snowCanvas.className = 'snowfall';
snowCanvas.setAttribute('aria-hidden', 'true');
document.body.append(snowCanvas);
const snowContext = snowCanvas.getContext('2d');
const snowButton = document.createElement('button');
snowButton.type = 'button';
seasonControls.append(snowButton);
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
let snowEnabled = readPreference('haus-snow') === 'on' || (readPreference('haus-snow') !== 'off' && !reducedMotion.matches);
let flakes = [], snowFrame = null, previousSnowTime = null, snowWidth = 0, snowHeight = 0;
function sizeSnow() {
  snowWidth = window.innerWidth; snowHeight = window.innerHeight;
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  snowCanvas.width = Math.round(snowWidth * ratio); snowCanvas.height = Math.round(snowHeight * ratio);
  snowContext?.setTransform(ratio, 0, 0, ratio, 0, 0);
  flakes = Array.from({length: Math.min(120, Math.max(45, Math.round(snowWidth / 12)))}, () => ({
    x: Math.random() * snowWidth, y: Math.random() * snowHeight,
    radius: 3 + Math.pow(Math.random(), 1.4) * 10, speed: 18 + Math.random() * 35,
    shape: Math.floor(Math.random() * 3), rotation: Math.random() * Math.PI, spin: (Math.random() - .5) * .5,
    phase: Math.random() * Math.PI * 2, drift: 5 + Math.random() * 11
  }));
}
function drawSnow(time) {
  snowFrame = null;
  if (!snowEnabled || document.hidden || !snowContext) return;
  const delta = previousSnowTime === null ? 0 : Math.min((time - previousSnowTime) / 1000, .05);
  previousSnowTime = time;
  snowContext.clearRect(0, 0, snowWidth, snowHeight);
  snowContext.lineCap = 'round';
  snowContext.lineJoin = 'round';
  for (const flake of flakes) {
    flake.y += flake.speed * delta;
    flake.x += Math.sin(time / 1600 + flake.phase) * flake.drift * delta;
    flake.rotation += flake.spin * delta;
    if (flake.y > snowHeight + 18) { flake.y = -18; flake.x = Math.random() * snowWidth; }
    if (flake.x < -18) flake.x = snowWidth + 18;
    if (flake.x > snowWidth + 18) flake.x = -18;
    snowContext.save();
    snowContext.translate(flake.x, flake.y);
    snowContext.rotate(flake.rotation);
    snowContext.beginPath();
    const r = flake.radius;
    for (let arm = 0; arm < 6; arm++) {
      const angle = arm * Math.PI / 3;
      const point = (along, across = 0) => [Math.cos(angle) * along - Math.sin(angle) * across, Math.sin(angle) * along + Math.cos(angle) * across];
      snowContext.moveTo(0, 0); snowContext.lineTo(...point(r));
      if (flake.shape !== 0) {
        for (const branch of (flake.shape === 2 ? [.44, .73] : [.62])) {
          snowContext.moveTo(...point(r * branch - r * .2, -r * .22));
          snowContext.lineTo(...point(r * branch));
          snowContext.lineTo(...point(r * branch - r * .2, r * .22));
        }
      }
      if (flake.shape === 2) {
        snowContext.moveTo(...point(r * .26));
        snowContext.lineTo(Math.cos(angle + Math.PI / 3) * r * .26, Math.sin(angle + Math.PI / 3) * r * .26);
      }
    }
    // A fine blue edge keeps white crystals visible over the white profile panels.
    snowContext.strokeStyle = 'rgba(112,155,199,.38)';
    snowContext.lineWidth = r > 8 ? 2.1 : 1.7;
    snowContext.stroke();
    snowContext.strokeStyle = 'rgba(255,255,255,.94)';
    snowContext.lineWidth = r > 8 ? 1.2 : .9;
    snowContext.stroke();
    snowContext.restore();
  }
  snowFrame = requestAnimationFrame(drawSnow);
}
function updateSnow() {
  if (snowFrame !== null) cancelAnimationFrame(snowFrame);
  snowFrame = null; previousSnowTime = null;
  snowCanvas.hidden = !snowEnabled;
  snowButton.textContent = snowEnabled ? 'Pause snow' : 'Let it snow';
  snowButton.setAttribute('aria-pressed', String(snowEnabled));
  if (snowEnabled && !document.hidden && snowContext) snowFrame = requestAnimationFrame(drawSnow);
}
snowButton.addEventListener('click', () => { snowEnabled = !snowEnabled; savePreference('haus-snow', snowEnabled ? 'on' : 'off'); updateSnow(); });
reducedMotion.addEventListener('change', () => { snowEnabled = !reducedMotion.matches; updateSnow(); });
window.addEventListener('resize', sizeSnow);
document.addEventListener('visibilitychange', updateSnow);
sizeSnow(); updateSnow();

// Browsers decide whether audible autoplay is allowed; a blocked attempt leaves a play control.
let holidayAudio = null, holidayTimer = null, holidayScheduled = false;
const musicButton = document.getElementById('music-toggle');
const quickMusicButton = document.createElement('button');
quickMusicButton.type = 'button';
if (musicButton) seasonControls.prepend(quickMusicButton);
function showMusicState(playing, message) {
  musicButton.textContent = playing ? '■' : '▶';
  musicButton.setAttribute('aria-pressed', String(playing));
  musicButton.setAttribute('aria-label', playing ? 'Stop Jingle Bells' : 'Play Jingle Bells');
  quickMusicButton.textContent = playing ? 'Stop music' : 'Play music';
  quickMusicButton.setAttribute('aria-pressed', String(playing));
  document.getElementById('music-status').textContent = message;
  musicButton.closest('.music-player').classList.toggle('playing', playing);
}
function stopHolidaySong() {
  const context = holidayAudio;
  holidayAudio = null; holidayScheduled = false;
  if (context) context.close().catch(() => {});
  clearTimeout(holidayTimer);
  showMusicState(false, 'Press play to listen.');
}
function scheduleHolidaySong(context) {
  if (context !== holidayAudio || context.state !== 'running' || holidayScheduled) return;
  holidayScheduled = true;
  const notes = [[659,.3],[659,.3],[659,.6],[659,.3],[659,.3],[659,.6],[659,.3],[784,.3],[523,.45],[587,.15],[659,.9],[698,.3],[698,.3],[698,.45],[698,.15],[698,.3],[659,.3],[659,.3],[659,.15],[659,.15],[659,.3],[587,.3],[587,.3],[659,.3],[587,.6],[784,.6]];
  let at = context.currentTime;
  for (const [frequency, duration] of notes) {
    const oscillator = context.createOscillator(), gain = context.createGain();
    oscillator.type = 'triangle'; oscillator.frequency.value = frequency;
    gain.gain.setValueAtTime(0, at); gain.gain.linearRampToValueAtTime(.065, at + .015); gain.gain.exponentialRampToValueAtTime(.001, at + duration * .88);
    oscillator.connect(gain); gain.connect(context.destination); oscillator.start(at); oscillator.stop(at + duration);
    at += duration;
  }
  showMusicState(true, 'Now playing: Jingle Bells.');
  holidayTimer = setTimeout(stopHolidaySong, (at - context.currentTime) * 1000 + 150);
}
function startHolidaySong() {
  const Audio = window.AudioContext || window.webkitAudioContext;
  if (!Audio) { showMusicState(false, 'Audio playback is not supported in this browser.'); return; }
  try {
    if (!holidayAudio) {
      holidayAudio = new Audio();
      const created = holidayAudio;
      created.addEventListener('statechange', () => scheduleHolidaySong(created));
    }
    const context = holidayAudio;
    showMusicState(false, 'Press play if the music hasn’t started.');
    context.resume().then(() => scheduleHolidaySong(context)).catch(() => {
      if (context === holidayAudio) showMusicState(false, 'Press play to listen.');
    });
    scheduleHolidaySong(context);
  } catch { showMusicState(false, 'Press play to listen.'); }
}
function toggleHolidaySong() {
  if (holidayScheduled) { savePreference('haus-music', 'off'); stopHolidaySong(); }
  else { savePreference('haus-music', 'on'); startHolidaySong(); }
}
if (musicButton) {
  musicButton.addEventListener('click', toggleHolidaySong);
  quickMusicButton.addEventListener('click', toggleHolidaySong);
  showMusicState(false, 'Press play to listen.');
  if (readPreference('haus-music') !== 'off') startHolidaySong();
}
