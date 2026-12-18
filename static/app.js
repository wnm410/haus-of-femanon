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
  if (e.defaultPrevented || form.hasAttribute('data-download')) return;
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

// Public-domain carol melodies; sources documented in README.
const musicToggle = document.getElementById('music-toggle');
if (musicToggle) {
  const musicPower = document.createElement('button');
  musicPower.type = 'button';
  seasonControls.prepend(musicPower);
  const player = document.getElementById('profile-song');
  const status = document.getElementById('music-status');
  let context = null;
  let scheduled = false;
  let trackIndex = 0;
  let verseIndex = 0;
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
  const joyMelody = [
    [72,1],[71,.75],[69,.25], [67,1.5],[65,.5], [64,1],[62,1],
    [60,1.5],[67,.5], [69,1.5],[69,.5], [71,1.5],[71,.5],
    [72,1.5],[72,.5], [72,.5],[71,.5],[69,.5],[67,.5],
    [67,.75],[65,.25],[64,.5],[72,.5], [72,.5],[71,.5],[69,.5],[67,.5],
    [67,.75],[65,.25],[64,.5],[64,.5], [64,.5],[64,.5],[64,.5],[64,.25],[65,.25],
    [67,1.5],[65,.25],[64,.25], [62,.5],[62,.5],[62,.5],[62,.25],[64,.25],
    [65,1.5],[64,.25],[62,.25], [60,.5],[72,1],[69,.5],
    [67,.75],[65,.25],[64,.5],[65,.5], [64,1],[62,1], [60,2]
  ];
  const major = [55,60,64], dominant = [55,59,62], subdominant = [57,60,65];
  // Build all twelve cumulative verses; schedule one verse at a time.
  function twelveDaysVerse(day) {
    const notes = [], chords = [];
    let cursor = 0;
    function phrase(line, chord = [60,64,67], flourish = false) {
      const duration = line.reduce((sum, note) => sum + note[1], 0);
      chords.push({at:cursor, duration, chord, day, flourish});
      notes.push(...line);
      cursor += duration;
    }
    phrase([[67,.5],[67,.5],[67,1],[72,.5],[72,.5],[72,1],[71,.5],[72,.5]]);
    phrase([[74,.5],[76,.5],[77,.5],[74,.5],[76,1],[null,1]], [60,65,69]);
    for (let gift = day; gift >= 6; gift--) {
      phrase([[79,.5],[79,.5],[74,.5],[76,.5],[77,.5],[74,.5]], [59,62,67]);
    }
    if (day >= 5) {
      // The familiar big pause for five gold rings, stretched for a little theatre.
      phrase([[79,3],[81,.75],[78,2.25],[79,5]], [59,62,67], true);
      phrase([[79,.5],[77,.5],[76,.5],[74,.5],[72,1]]);
      phrase([[77,1],[72,1],[76,1]], [60,65,69]);
      phrase([[74,.5],[72,.5],[71,.5],[69,.5],[67,1],[76,.5],[77,.5]], [59,62,67]);
    } else {
      for (let gift = day; gift >= 2; gift--) {
        phrase([[79,1],[74,.5],[76,.5],[77,1]], [59,62,67]);
      }
      phrase(day > 1 ? [[76,.5],[77,.5]] : [[77,.5]], [60,65,69]);
    }
    phrase([[79,1],[81,.5],[77,.5],[76,.5],[72,.5],[74,1]]);
    phrase([[72,day === 12 ? 4 : 2],[null,1]]);
    return {melody:notes, chords, bass:[], harmony:[]};
  }
  const tracks = [
    {title:'Coventry Carol', tempo:72, barBeats:3, melody, bass, harmony},
    {title:'Joy to the World', tempo:76, barBeats:2, melody:joyMelody,
      bass:[48,48,43,48,41,43,48,48,48,48,48,48,48,43,43,48,48,43,48],
      harmony:[major,major,dominant,major,subdominant,dominant,major,
        major,major,major,major,major,major,dominant,dominant,major,major,dominant,major]}
    ,{title:'The Twelve Days of Christmas', tempo:112, barBeats:4,
      verses:Array.from({length:12}, (_, i) => twelveDaysVerse(i + 1))}
  ];
  const nextButton = document.createElement('button');
  nextButton.type = 'button';
  nextButton.textContent = '»';
  nextButton.setAttribute('aria-label', 'Next song');
  musicToggle.after(nextButton);
  function showState(playing) {
    player.classList.toggle('playing', playing);
    musicToggle.textContent = playing ? '■' : '▶';
    musicToggle.setAttribute('aria-label', (playing ? 'Stop ' : 'Play ') + tracks[trackIndex].title);
    document.getElementById('song-title').textContent = tracks[trackIndex].title;
    musicToggle.setAttribute('aria-pressed', String(playing));
    musicPower.textContent = playing ? 'Stop music' : 'Play music';
    musicPower.setAttribute('aria-pressed', String(playing));
    status.textContent = `${tracks[trackIndex].verses ? `Day ${verseIndex + 1} of 12` : 'Music box'} · ${trackIndex + 1} of ${tracks.length} · ${playing ? 'playing' : 'press play'}`;
  }
  function setPlaybackSession(type) {
    // Safari can treat explicitly requested music as media even in silent mode.
    try { if (navigator.audioSession) navigator.audioSession.type = type; } catch (_) {}
  }
  function stopMusic() {
    const old = context;
    context = null;
    scheduled = false;
    if (old && old.state !== 'closed') old.close().catch(() => {});
    setPlaybackSession('auto');
    showState(false);
  }
  function startMusic(explicit = false) {
    if (explicit) setPlaybackSession('playback');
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
        const song = tracks[trackIndex];
        const track = song.verses ? {...song, ...song.verses[verseIndex]} : song;
        const beat = 60 / track.tempo;
        const beginning = audio.currentTime + 0.08;
        let position = 0;
        for (const [note, length] of track.melody) {
          if (note !== null) bell(note, beginning + position * beat, length * beat + 0.85, 0.19);
          position += length;
        }
        track.bass.forEach((note, bar) => bell(note, beginning + bar * track.barBeats * beat, (track.barBeats + 0.4) * beat, 0.075, false, true));
        track.harmony.forEach((chord, bar) => {
          const at = beginning + bar * track.barBeats * beat;
          // Warm sustained middle voices, with a quiet upper bell on each beat.
          chord.forEach(note => bell(note, at, (track.barBeats + 0.5) * beat, 0.024, false, true));
          (track.barBeats === 3 ? [0,2,1] : [0,2]).forEach((voice, step) => bell(chord[voice] + 12,
            at + step * beat, 1.8 * beat, 0.032));
        });
        for (const cue of track.chords || []) {
          const at = beginning + cue.at * beat;
          const duration = cue.duration * beat;
          const fullness = 0.6 + cue.day / 30;
          bell(cue.chord[0] - 12, at, duration + 0.15, 0.06, false, true);
          if (cue.day >= 3 || cue.flourish) {
            cue.chord.forEach(note => bell(note, at, duration + 0.15,
              (cue.flourish ? 0.04 : 0.022) * fullness, false, true));
          }
          const interval = cue.day >= 9 ? 0.5 : cue.day >= 6 ? 1 : 2;
          for (let offset = 0, step = 0; offset < cue.duration; offset += interval, step++) {
            const note = cue.chord[[0,2,1,2][step % 4]] + 12;
            bell(note, at + offset * beat, beat * 1.25, 0.028 * fullness);
            if (cue.flourish) bell(note + 12, at + offset * beat, beat * 1.5, 0.018);
          }
        }
        showState(true);
        // An audio-clock marker advances the playlist even if browser timers are throttled.
        const marker = audio.createOscillator();
        const silence = audio.createGain();
        silence.gain.value = 0;
        marker.connect(silence);
        silence.connect(audio.destination);
        marker.start(beginning);
        marker.stop(beginning + position * beat + 1.3);
        marker.onended = () => {
          marker.disconnect(); silence.disconnect(); output.disconnect();
          if (context !== audio) return;
          if (song.verses && verseIndex + 1 < song.verses.length) verseIndex++;
          else { verseIndex = 0; trackIndex = (trackIndex + 1) % tracks.length; }
          scheduled = false;
          schedule();
        };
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
      startMusic(true);
    }
  }
  nextButton.addEventListener('click', () => {
    const wasPlaying = context && context.state === 'running';
    stopMusic();
    trackIndex = (trackIndex + 1) % tracks.length;
    verseIndex = 0;
    showState(false);
    if (wasPlaying) startMusic(true);
  });
  musicToggle.addEventListener('click', toggleMusic);
  musicPower.addEventListener('click', toggleMusic);
  window.addEventListener('pagehide', stopMusic);
  showState(false);
  // Touch devices start only on a tap, avoiding an inaudible autoplay/Stop state.
  if (!navigator.maxTouchPoints && readPreference('haus-music') !== 'off') startMusic();
}

// Render previews with the same drawing code as the printable PDF.
const labelDesign = document.getElementById('label-design');
if (labelDesign) {
  const preview = document.getElementById('label-preview-image');
  const status = document.getElementById('label-preview-status');
  const fields = ['layout', 'font', 'color', 'border', 'alignment'];
  const refreshPreview = () => {
    const params = new URLSearchParams(fields.map(name => [name, labelDesign.elements[name].value]));
    const capacity = { '5160': 30, '5161': 20, '5163': 10 }[labelDesign.elements.layout.value];
    labelDesign.elements.start.max = capacity;
    status.textContent = 'Updating preview…';
    preview.src = '/admin/labels/preview?' + params.toString();
  };
  fields.forEach(name => labelDesign.elements[name].addEventListener('change', refreshPreview));
  preview.addEventListener('load', () => { status.textContent = 'Preview ready. Borders use the selected text color.'; });
  preview.addEventListener('error', () => { status.textContent = 'Preview could not load. Refresh the page to try again.'; });
}
