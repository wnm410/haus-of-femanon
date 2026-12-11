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

// The official player stays in an isolated iframe; no third-party scripts run in our page.
const officialPlayer = document.getElementById('holiday-player');
if (officialPlayer) {
  const musicPower = document.createElement('button');
  musicPower.type = 'button';
  seasonControls.prepend(musicPower);
  let musicEnabled = readPreference('haus-music') !== 'off';
  function updateOfficialMusic() {
    officialPlayer.hidden = !musicEnabled;
    document.getElementById('player-off').hidden = musicEnabled;
    musicPower.textContent = musicEnabled ? 'Turn music off' : 'Turn music on';
    musicPower.setAttribute('aria-pressed', String(musicEnabled));
    if (musicEnabled) {
      const source = new URL(officialPlayer.dataset.src);
      officialPlayer.src = source.toString();
    } else {
      // Removing the source stops playback even when the player is off screen.
      officialPlayer.removeAttribute('src');
    }
  }
  musicPower.addEventListener('click', () => {
    musicEnabled = !musicEnabled;
    savePreference('haus-music', musicEnabled ? 'on' : 'off');
    updateOfficialMusic();
  });
  updateOfficialMusic();
}
