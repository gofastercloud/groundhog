// Groundhog 06:00 Chrono-Burrow interactive docs:
// Split-flap rebuild timeline scrubber, scroll-coupled Three.js horological gyroscope,
// 3D isometric strata cutaway, hardware patchbay YAML builder, threat spotlight & CLI demos.

import { mountDemos } from './demos.js';

const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ── Load Structured Fixture Data (#wireframe-data) ─────────────────────── */
function loadWireframeData() {
  const raw = document.getElementById('wireframe-data');
  if (!raw) return null;
  try {
    return JSON.parse(raw.textContent);
  } catch {
    return null;
  }
}

const DATA = loadWireframeData() || { timeline: [], layers: {}, presets: {} };

// Shared reactive state read by the Three.js horological scene
const sceneState = {
  gyroSpeed: 0.14,
  activeStratum: 'core',
  exploded: true,
  theme: 'burrow',
};

/* ── 0. Header Scroll State & Night Burrow / 06:00 Daylight Shutter ─────── */
const siteHeader = document.getElementById('site-header');
function syncHeaderScroll() {
  if (!siteHeader) return;
  siteHeader.classList.toggle('scrolled', window.scrollY > 14);
}
window.addEventListener('scroll', syncHeaderScroll, { passive: true });
syncHeaderScroll();

const themeBtn = document.getElementById('theme-toggle');
const themeLabel = document.getElementById('theme-label');
function applyTheme(nextTheme) {
  sceneState.theme = nextTheme;
  document.documentElement.setAttribute('data-theme', nextTheme);
  if (themeBtn) themeBtn.setAttribute('data-state', nextTheme);
  if (themeLabel) {
    themeLabel.textContent = nextTheme === 'daylight' ? '06:00 DAYLIGHT' : 'NIGHT BURROW';
  }
  window.dispatchEvent(new CustomEvent('groundhog:theme', { detail: { theme: nextTheme } }));
}

themeBtn?.addEventListener('click', () => {
  const next = sceneState.theme === 'burrow' ? 'daylight' : 'burrow';
  applyTheme(next);
});

/* ── 1. Three.js Horological Chrono-Gyroscope & 3-Strata Voxel Core ─────── */
async function initThreeScene() {
  if (prefersReducedMotion) return;
  const canvas = document.getElementById('bg-canvas');
  if (!canvas) return;

  try {
    const THREE = await import('three');

    const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(window.innerWidth, window.innerHeight);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(44, window.innerWidth / window.innerHeight, 0.1, 120);
    camera.position.set(0, 0, 21);

    const rig = new THREE.Group();
    rig.position.set(4.2, 0.4, -2);
    scene.add(rig);

    // Outer Vernier mint ring
    const outerMat = new THREE.MeshBasicMaterial({
      color: 0x5df2d6,
      transparent: true,
      opacity: 0.22,
    });
    const outerRing = new THREE.Mesh(new THREE.TorusGeometry(7.6, 0.032, 16, 160), outerMat);
    outerRing.rotation.set(0.68, -0.32, 0);
    rig.add(outerRing);

    // 60 horological minute tick marks around the outer ring
    const tickPositions = [];
    for (let i = 0; i < 60; i++) {
      const angle = (i / 60) * Math.PI * 2;
      const innerR = i % 5 === 0 ? 7.05 : 7.28;
      const outerR = 7.52;
      tickPositions.push(
        Math.cos(angle) * innerR,
        Math.sin(angle) * innerR,
        0,
        Math.cos(angle) * outerR,
        Math.sin(angle) * outerR,
        0,
      );
    }
    const tickGeo = new THREE.BufferGeometry();
    tickGeo.setAttribute('position', new THREE.Float32BufferAttribute(tickPositions, 3));
    const tickMat = new THREE.LineBasicMaterial({
      color: 0x5df2d6,
      transparent: true,
      opacity: 0.2,
    });
    const tickDial = new THREE.LineSegments(tickGeo, tickMat);
    outerRing.add(tickDial);

    // Middle alloy gimbal ring
    const midMat = new THREE.MeshBasicMaterial({
      color: 0x8ea39c,
      transparent: true,
      opacity: 0.14,
    });
    const midRing = new THREE.Mesh(new THREE.TorusGeometry(9.5, 0.02, 12, 140), midMat);
    midRing.rotation.set(1.14, 0.42, 0);
    rig.add(midRing);

    // Inner signal-terracotta escapement ring
    const innerMat = new THREE.MeshBasicMaterial({
      color: 0xff7847,
      transparent: true,
      opacity: 0.18,
    });
    const innerRing = new THREE.Mesh(new THREE.TorusGeometry(5.1, 0.024, 14, 120), innerMat);
    innerRing.rotation.set(-0.52, 0.64, 0);
    rig.add(innerRing);

    // Three isometric strata wireframe cubes floating inside the gyroscope
    const strataGroup = new THREE.Group();
    strataGroup.rotation.set(0.45, 0.62, 0);
    rig.add(strataGroup);

    const slabGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(2.35, 0.42, 2.35));
    const strataDefs = [
      { key: 'local', baseY: 1.15, color: 0xff7847 },
      { key: 'custom', baseY: 0, color: 0x5df2d6 },
      { key: 'core', baseY: -1.15, color: 0x9ab0a8 },
    ];
    const strataMeshes = strataDefs.map((def) => {
      const mat = new THREE.LineBasicMaterial({
        color: def.color,
        transparent: true,
        opacity: 0.28,
      });
      const lines = new THREE.LineSegments(slabGeo, mat);
      lines.position.y = def.baseY;
      lines.userData = def;
      strataGroup.add(lines);
      return lines;
    });

    window.addEventListener('groundhog:theme', (e) => {
      const isDay = e.detail?.theme === 'daylight';
      outerMat.color.setHex(isDay ? 0x087f6b : 0x5df2d6);
      tickMat.color.setHex(isDay ? 0x087f6b : 0x5df2d6);
      innerMat.color.setHex(isDay ? 0xc84718 : 0xff7847);
      midMat.color.setHex(isDay ? 0x4b5955 : 0x8ea39c);
    });

    let pointerX = 0;
    let pointerY = 0;
    window.addEventListener(
      'pointermove',
      (e) => {
        pointerX = (e.clientX / window.innerWidth - 0.5) * 0.9;
        pointerY = (e.clientY / window.innerHeight - 0.5) * 0.7;
      },
      { passive: true },
    );

    window.addEventListener('resize', () => {
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    });

    const clock = new THREE.Clock();
    function animate() {
      requestAnimationFrame(animate);
      const dt = clock.getDelta();
      const scrollRatio = Math.min(window.scrollY / Math.max(document.body.scrollHeight - window.innerHeight, 1), 1);

      rig.rotation.y += (pointerX * 0.35 + scrollRatio * 0.9 - rig.rotation.y) * 0.04;
      rig.rotation.x += (pointerY * 0.25 - rig.rotation.x) * 0.04;

      outerRing.rotation.z += dt * sceneState.gyroSpeed;
      midRing.rotation.z -= dt * (sceneState.gyroSpeed * 0.55);
      innerRing.rotation.z += dt * (sceneState.gyroSpeed * 1.35);
      strataGroup.rotation.y += dt * 0.18;

      const spread = sceneState.exploded ? 1.18 : 0.48;
      strataMeshes.forEach((mesh) => {
        const targetY = Math.sign(mesh.userData.baseY) * spread;
        mesh.position.y += (targetY - mesh.position.y) * 0.08;
        const isSelected = mesh.userData.key === sceneState.activeStratum;
        const targetOpacity = isSelected ? 0.55 : 0.18;
        mesh.material.opacity += (targetOpacity - mesh.material.opacity) * 0.1;
      });

      renderer.render(scene, camera);
    }
    animate();
  } catch {
    // Clean fallback when offline or headless WebGL is unavailable.
  }
}

/* ── 2. Hero Viewfinder Tactile Perspective Tilt ────────────────────────── */
function initViewfinderTilt() {
  if (prefersReducedMotion) return;
  const card = document.getElementById('hero-viewfinder');
  if (!card) return;

  card.addEventListener('pointermove', (e) => {
    const rect = card.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width - 0.5;
    const y = (e.clientY - rect.top) / rect.height - 0.5;
    card.style.setProperty('--tilt-x', `${(-y * 6).toFixed(2)}deg`);
    card.style.setProperty('--tilt-y', `${(x * 7).toFixed(2)}deg`);
  });

  card.addEventListener('pointerleave', () => {
    card.style.setProperty('--tilt-x', '0deg');
    card.style.setProperty('--tilt-y', '0deg');
  });
}

/* ── 3. Split-Flap 06:00 -> 06:15 Timeline Scrubber ─────────────────────── */
function flipCardText(el, nextValue) {
  if (!el || el.textContent === nextValue) return;
  el.textContent = nextValue;
  if (prefersReducedMotion) return;
  el.classList.remove('is-flipping');
  void el.offsetWidth;
  el.classList.add('is-flipping');
}

function setTimelineStep(index) {
  const step = DATA.timeline[index];
  if (!step) return;

  flipCardText(document.getElementById('flap-hh'), step.hh);
  flipCardText(document.getElementById('flap-mm'), step.mm);

  const codeEl = document.getElementById('chrono-phase-code');
  const titleEl = document.getElementById('chrono-phase-title');
  const summaryEl = document.getElementById('readout-summary');
  const shellEl = document.getElementById('readout-shell');
  const cmdEl = document.getElementById('hero-cmd');
  const hudEl = document.getElementById('hud-stratum-chip');
  const headerClock = document.getElementById('header-loop-clock');
  const slider = document.getElementById('timeloop-slider');

  if (codeEl) codeEl.textContent = step.code;
  if (titleEl) titleEl.textContent = step.title;
  if (summaryEl) summaryEl.textContent = step.summary;
  if (shellEl) shellEl.textContent = step.shell;
  if (cmdEl) cmdEl.textContent = step.cmd;
  if (hudEl) hudEl.textContent = step.hud;
  if (headerClock) headerClock.textContent = `LOOP ${step.hh}:${step.mm} / 06:15`;
  if (slider && Number(slider.value) !== index) slider.value = String(index);

  sceneState.gyroSpeed = step.gyroSpeed || 0.16;

  document.querySelectorAll('.time-stop').forEach((btn, idx) => {
    const active = idx === index;
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-selected', String(active));
  });
}

document.querySelectorAll('.time-stop').forEach((btn) => {
  btn.addEventListener('click', () => {
    setTimelineStep(Number(btn.dataset.minute || 0));
  });
});

document.getElementById('timeloop-slider')?.addEventListener('input', (e) => {
  setTimelineStep(Number(e.target.value));
});

/* ── 4. 3D Isometric Exploded Strata Cutaway ────────────────────────────── */
function renderLayer(key) {
  const data = DATA.layers?.[key];
  const el = document.getElementById('layer-inspector');
  if (!el || !data) return;

  sceneState.activeStratum = key;

  el.innerHTML = `
    <div class="inspector-top">
      <span class="inspector-kicker">${data.stratum}</span>
      <h3>${data.title}</h3>
      <p class="layer-desc">${data.desc}</p>
    </div>
    <div class="inspector-meta-grid">
      <div class="inspector-meta-box">
        <span>PRECEDENCE RANK</span>
        <strong>${data.precedence}</strong>
      </div>
      <div class="inspector-meta-box">
        <span>GIT TRACKING POLICY</span>
        <strong>${data.gitPolicy}</strong>
      </div>
    </div>
    <pre class="tree-block">${data.tree}</pre>
    <p class="layer-note">${data.note}</p>
  `;

  document.querySelectorAll('.iso-plate').forEach((plate) => {
    const active = plate.dataset.layer === key;
    plate.classList.toggle('active', active);
    plate.setAttribute('aria-selected', String(active));
  });
}

document.querySelectorAll('.iso-plate').forEach((plate) => {
  plate.addEventListener('click', () => renderLayer(plate.dataset.layer));
});

const explodeBtn = document.getElementById('explode-strata-btn');
const isoViewport = document.getElementById('iso-viewport');
explodeBtn?.addEventListener('click', () => {
  sceneState.exploded = !sceneState.exploded;
  isoViewport?.setAttribute('data-exploded', String(sceneState.exploded));
  explodeBtn.setAttribute('aria-pressed', String(sceneState.exploded));
  explodeBtn.textContent = `Exploded view: ${sceneState.exploded ? 'ON' : 'COMPACT'}`;
});

// Keyboard shortcuts 1 / 2 / 3 to inspect strata quickly when not typing in an input
window.addEventListener('keydown', (e) => {
  if (e.target && ['INPUT', 'TEXTAREA', 'SELECT', 'VIDEO'].includes(e.target.tagName)) return;
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === '1') renderLayer('core');
  if (e.key === '2') renderLayer('custom');
  if (e.key === '3') renderLayer('local');
});

/* ── 5. Hardware Patchbay custom/config.yml Builder & Presets ───────────── */
function updateYamlPreview() {
  const flags = {};
  document.querySelectorAll('.flag-toggle').forEach((input) => {
    flags[input.dataset.flag] = input.checked;
  });

  const moshRow = document.getElementById('mosh-row');
  const moshInput = document.querySelector('.flag-toggle[data-flag="mosh_enabled"]');
  if (moshRow && moshInput) {
    moshInput.disabled = !flags.remote_login_enabled;
    moshRow.classList.toggle('is-disabled', !flags.remote_login_enabled);
  }

  // Live security posture readout
  const portsEl = document.getElementById('posture-ports');
  const pamEl = document.getElementById('posture-pam');
  if (portsEl) {
    if (!flags.remote_login_enabled) {
      portsEl.textContent = '0 listening (sealed)';
    } else if (flags.mosh_enabled) {
      portsEl.textContent = 'TCP 22 (ML-KEM-768) + UDP Mosh';
    } else {
      portsEl.textContent = 'TCP 22 (ML-KEM-768 key-only)';
    }
  }
  if (pamEl) {
    const chain = ['reattach'];
    if (flags.immurok_enabled) chain.push('immurok');
    if (flags.yubikey_enabled) chain.push('u2f (UID 0)');
    chain.push('Touch ID');
    pamEl.textContent = chain.join(' → ');
  }

  const lines = [
    '---',
    '# custom/config.yml: separate private Groundhog overlay',
    '',
    `antigravity_enabled: ${flags.antigravity_enabled}`,
    `remote_login_enabled: ${flags.remote_login_enabled}`,
  ];
  if (flags.remote_login_enabled) {
    lines.push(`mosh_enabled: ${flags.mosh_enabled}`);
  }
  lines.push(
    `yubikey_enabled: ${flags.yubikey_enabled}`,
    `immurok_enabled: ${flags.immurok_enabled}`,
    '',
    'dock_apps:',
    '  - /System/Applications/Mail.app',
    '  - /Applications/Google Chrome.app',
    '  - /Applications/Visual Studio Code.app',
    '  - /Applications/Ghostty.app',
  );

  const out = document.getElementById('yaml-output');
  if (out) out.textContent = lines.join('\n');
}

document.querySelectorAll('.flag-toggle').forEach((toggle) => {
  toggle.addEventListener('change', () => {
    document.querySelectorAll('.preset-btn').forEach((b) => b.classList.remove('active'));
    updateYamlPreview();
  });
});

document.querySelectorAll('.preset-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    const preset = DATA.presets?.[btn.dataset.preset];
    if (!preset) return;
    document.querySelectorAll('.preset-btn').forEach((b) => b.classList.remove('active'));
    btn.classList.add('active');
    document.querySelectorAll('.flag-toggle').forEach((input) => {
      const key = input.dataset.flag;
      if (key in preset) input.checked = Boolean(preset[key]);
    });
    updateYamlPreview();
  });
});

/* ── 6. Interactive Threat Vector Spotlight ─────────────────────────────── */
document.querySelectorAll('.threat-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    const vector = btn.dataset.threat || 'all';
    document.querySelectorAll('.threat-btn').forEach((b) => b.classList.toggle('active', b === btn));

    document.querySelectorAll('[data-control]').forEach((card) => {
      if (vector === 'all') {
        card.classList.remove('is-dimmed', 'is-spotlight');
        return;
      }
      const tags = (card.dataset.threats || '').split(',');
      const matches = tags.includes(vector);
      card.classList.toggle('is-spotlight', matches);
      card.classList.toggle('is-dimmed', !matches);
    });
  });
});

/* ── 7. Scroll Reveals & Clipboard Helpers ──────────────────────────────── */
function initScrollReveals() {
  const targets = document.querySelectorAll('.reveal');
  if (prefersReducedMotion || !('IntersectionObserver' in window)) return;

  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.remove('reveal-pending');
          entry.target.classList.add('reveal-visible');
          observer.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.08, rootMargin: '0px 0px -24px 0px' },
  );

  targets.forEach((el) => {
    const rect = el.getBoundingClientRect();
    if (rect.top > window.innerHeight * 0.92) {
      el.classList.add('reveal-pending');
      observer.observe(el);
    }
  });
}

async function copyText(text, btn) {
  try {
    await navigator.clipboard.writeText(text);
    const orig = btn.textContent;
    btn.textContent = 'Copied ✓';
    btn.classList.add('copied');
    setTimeout(() => {
      btn.textContent = orig;
      btn.classList.remove('copied');
    }, 1800);
  } catch {
    btn.textContent = 'Copy failed';
  }
}

document.querySelectorAll('[data-copy-target]').forEach((btn) => {
  btn.addEventListener('click', () => {
    const target = document.getElementById(btn.dataset.copyTarget);
    if (target) copyText(target.textContent.trim(), btn);
  });
});

document.getElementById('copy-yaml-btn')?.addEventListener('click', (e) => {
  const out = document.getElementById('yaml-output');
  if (out) copyText(out.textContent, e.currentTarget);
});

/* ── Boot ───────────────────────────────────────────────────────────────── */
initThreeScene();
initViewfinderTilt();
initScrollReveals();
setTimelineStep(0);
renderLayer('core');
updateYamlPreview();
mountDemos(document.getElementById('demo-root'), { copyText, prefersReducedMotion });
