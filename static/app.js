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

// Traditional Coventry Carol; public-domain melody source documented in README.
const musicToggle = document.getElementById('music-toggle');
if (musicToggle) {
  const musicPower = document.createElement('button');
  musicPower.type = 'button';
  seasonControls.prepend(musicPower);
  const player = document.getElementById('profile-song');
  const status = document.getElementById('music-status');
  let context = null;
  let scheduled = false;
  let finishTimer = null;
  const melody = [
    [69,1],[69,1],[68,1], [69,2],[72,1], [71,2],[69,1], [68,3],
    [69,1],[71,1],[72,1], [74,2],[71,1], [69,4],[null,1],[76,1],
    [74,2],[72,1], [71,2],[72,1], [71,2],[69,1], [68,3],
    [69,1],[68,1],[69,1], [74,2],[71,1], [73,6]
  ];
  // Sparse accompaniment, one soft bass note per bar.
  const bass = [45,45,50,40,45,50,45,45,43,40,50,40,45,50,45,45];
  const harmony = [
    [57,60,64],[57,60,64],[57,62,65],[56,59,64],
    [57,60,64],[57,62,65],[57,60,64],[55,60,64],
    [55,59,62],[56,59,64],[57,62,65],[56,59,64],
    [57,60,64],[57,62,65],[57,61,64],[57,61,64]
  ];
  function showState(playing) {
    player.classList.toggle('playing', playing);
    musicToggle.textContent = playing ? '■' : '▶';
    musicToggle.setAttribute('aria-label', playing ? 'Stop Coventry Carol' : 'Play Coventry Carol');
    musicToggle.setAttribute('aria-pressed', String(playing));
    musicPower.textContent = playing ? 'Stop music' : 'Play music';
    musicPower.setAttribute('aria-pressed', String(playing));
    status.textContent = playing ? 'Music box · playing' : 'Music box · press play';
  }
  function stopMusic() {
    clearTimeout(finishTimer);
    const old = context;
    context = null;
    scheduled = false;
    if (old && old.state !== 'closed') old.close().catch(() => {});
    showState(false);
  }
  function startMusic() {
    const Audio = window.AudioContext || window.webkitAudioContext;
    if (!Audio) {
      status.textContent = 'Music is unavailable in this browser';
      return;
    }
    try {
      if (!context || context.state === 'closed') context = new Audio();
      const audio = context;
      function schedule() {
        if (context !== audio || scheduled || audio.state !== 'running') return;
        scheduled = true;
        const output = audio.createGain();
        output.gain.value = 0.55;
        output.connect(audio.destination);
        function bell(note, at, duration, level, harmonics = true, sustained = false) {
          const frequency = 440 * Math.pow(2, (note - 69) / 12);
          for (const [multiple, strength] of (harmonics ? [[1,1],[2,0.22],[3,0.06]] : [[1,1]])) {
            const oscillator = audio.createOscillator();
            const envelope = audio.createGain();
            oscillator.type = 'sine';
            oscillator.frequency.value = frequency * multiple;
            envelope.gain.setValueAtTime(0, at);
            envelope.gain.linearRampToValueAtTime(level * strength, at + (sustained ? 0.18 : 0.018));
            envelope.gain.exponentialRampToValueAtTime(level * strength * 0.55, at + duration * 0.65);
            envelope.gain.exponentialRampToValueAtTime(0.0001, at + duration);
            oscillator.connect(envelope);
            envelope.connect(output);
            oscillator.start(at);
            oscillator.stop(at + duration + 0.03);
            oscillator.onended = () => { oscillator.disconnect(); envelope.disconnect(); };
          }
        }
        const beat = 60 / 72;
        const beginning = audio.currentTime + 0.08;
        let position = 0;
        for (const [note, length] of melody) {
          if (note !== null) bell(note, beginning + position * beat, length * beat + 0.85, 0.19);
          position += length;
        }
        bass.forEach((note, bar) => bell(note, beginning + bar * 3 * beat, 3.4 * beat, 0.075, false, true));
        harmony.forEach((chord, bar) => {
          const at = beginning + bar * 3 * beat;
          // Warm sustained middle voices, with a quiet upper bell on each beat.
          chord.forEach(note => bell(note, at, 3.5 * beat, 0.024, false, true));
          [0,2,1].forEach((voice, step) => bell(chord[voice] + 12,
            at + step * beat, 1.8 * beat, 0.032));
        });
        showState(true);
        finishTimer = setTimeout(stopMusic, (position * beat + 1.0) * 1000);
      }
      audio.onstatechange = () => {
        schedule();
        if (context === audio && scheduled) showState(audio.state === 'running');
      };
      audio.resume().then(schedule).catch(() => {
        if (context === audio) stopMusic();
      });
      schedule();
    } catch (_) {
      stopMusic();
      status.textContent = 'Music is unavailable in this browser';
    }
  }
  function toggleMusic() {
    if (context && context.state === 'running' && scheduled) {
      savePreference('haus-music', 'off');
      stopMusic();
    } else {
      savePreference('haus-music', 'on');
      startMusic();
    }
  }
  musicToggle.addEventListener('click', toggleMusic);
  musicPower.addEventListener('click', toggleMusic);
  window.addEventListener('pagehide', stopMusic);
  showState(false);
  if (readPreference('haus-music') !== 'off') startMusic();
}
