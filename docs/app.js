// Groundhog interactive docs — Header scroll state, restrained Three.js backdrop,
// scroll reveals, modular demo + agency mounts, layer explorer & custom/config.yml builder.

import { mountDemos } from './demos.js';
import { mountInfographic } from './infographic.js';

const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ── 0. Header Scroll Surface Separation ────────────────────────────────── */
const siteHeader = document.getElementById('site-header');
function syncHeaderScroll() {
  if (!siteHeader) return;
  siteHeader.classList.toggle('scrolled', window.scrollY > 16);
}
window.addEventListener('scroll', syncHeaderScroll, { passive: true });
syncHeaderScroll();

/* ── 1. Restrained Three.js Backdrop ────────────────────────────────────── */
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
    const camera = new THREE.PerspectiveCamera(48, window.innerWidth / window.innerHeight, 0.1, 100);
    camera.position.z = 18;

    const root = new THREE.Group();
    scene.add(root);

    const torusGeo = new THREE.TorusGeometry(6.8, 0.03, 14, 120);
    const torusMat = new THREE.MeshBasicMaterial({
      color: 0x94e2d5,
      transparent: true,
      opacity: 0.22,
    });
    const torus = new THREE.Mesh(torusGeo, torusMat);
    torus.rotation.x = 0.72;
    torus.rotation.y = -0.3;
    root.add(torus);

    const ringGeo = new THREE.TorusGeometry(8.9, 0.018, 12, 120);
    const ringMat = new THREE.MeshBasicMaterial({
      color: 0xa6adc8,
      transparent: true,
      opacity: 0.12,
    });
    const ring = new THREE.Mesh(ringGeo, ringMat);
    ring.rotation.x = 1.12;
    ring.rotation.y = 0.38;
    root.add(ring);

    const starCount = 160;
    const positions = new Float32Array(starCount * 3);
    for (let i = 0; i < starCount; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 38;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 26;
      positions[i * 3 + 2] = (Math.random() - 0.5) * 20 - 5;
    }
    const starGeo = new THREE.BufferGeometry();
    starGeo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    const starMat = new THREE.PointsMaterial({
      color: 0xa6adc8,
      size: 0.06,
      transparent: true,
      opacity: 0.35,
    });
    const stars = new THREE.Points(starGeo, starMat);
    scene.add(stars);

    let mouseX = 0;
    let mouseY = 0;
    window.addEventListener(
      'pointermove',
      (e) => {
        mouseX = (e.clientX / window.innerWidth - 0.5) * 1.1;
        mouseY = (e.clientY / window.innerHeight - 0.5) * 0.8;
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
      const t = clock.getElapsedTime();

      root.rotation.y += (mouseX * 0.25 - root.rotation.y) * 0.025;
      root.rotation.x += (mouseY * 0.18 - root.rotation.x) * 0.025;

      torus.rotation.z = t * 0.1;
      ring.rotation.z = -t * 0.07;
      stars.rotation.y = t * 0.01;

      renderer.render(scene, camera);
    }
    animate();
  } catch {
    // Graceful silent fallback when offline or WebGL unavailable.
  }
}

/* ── 2. Subtle Scroll Reveals ───────────────────────────────────────────── */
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

/* ── 3. Interactive Layer Explorer ──────────────────────────────────────── */
const LAYERS = {
  core: {
    title: '01 · Public Core (groundhog)',
    desc: 'Shared, hardware-agnostic defaults that work cleanly for any macOS developer on day one.',
    tree: `groundhog/
├── ansible/            # roles & 9 opt-in flags
├── homebrew/.Brewfile  # Core CLIs, casks & fonts
├── zsh/ nushell/       # Login zsh + Nushell stack
├── ghostty/ tmux/ nvim/# Terminal & Mocha editors
├── ssh/.ssh/config     # Secretive + ML-KEM-768 PQC
├── src/groundhog/      # Stdlib CLI & curses TUI
├── custom.example/     # Starter for init-custom
└── tests/              # 185+ pytest & 246+ shell`,
    note: 'Safe to git pull upstream improvements forever — zero personal data touches this repo.',
  },
  custom: {
    title: '02 · Private Overlay (groundhog/custom/)',
    desc: 'Your own private Git repo (e.g. groundhog-private), git-ignored by Groundhog and wired automatically.',
    tree: `custom/                 # Separate private git repo
├── config.yml          # Feature flags, broker IDs & dock_apps
├── Brewfile            # Personal apps, cloud CLIs & MAS
├── gitconfig           # Personal user.name & user.email
├── links.conf          # SSH hosts, keys, AWS & agent files
├── copies.conf         # App-managed copies (link / capture)
├── agency-kb/          # Cross-project BM25 markdown KB
└── tasks.yml           # Private Ansible tasks (--tags custom)`,
    note: 'Run ./groundhog init-custom once to scaffold and push your own private overlay.',
  },
  local: {
    title: '03 · Per-Machine Local Overrides (Untracked)',
    desc: 'Machine-specific tweaks that stay strictly on one Mac.',
    tree: `ansible/vars/config.yml   # Single-Mac Ansible var overrides
homebrew/.Brewfile.local  # Machine-only extra Brew entries
~/.gitconfig.local        # Per-Mac signing key or work email
~/.ssh/config.local       # Temporary / work SSH host entries
~/.zshrc.local            # One-off shell customisations`,
    note: 'Highest precedence; never committed to either public or private Git repos.',
  },
};

function renderLayer(key) {
  const data = LAYERS[key];
  const el = document.getElementById('layer-inspector');
  if (!el || !data) return;
  el.innerHTML = `
    <h3>${data.title}</h3>
    <p class="layer-desc">${data.desc}</p>
    <pre class="tree-block">${data.tree}</pre>
    <p class="layer-note">${data.note}</p>
  `;
}

document.querySelectorAll('.layer-tab').forEach((tab) => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.layer-tab').forEach((t) => {
      t.classList.remove('active');
      t.setAttribute('aria-selected', 'false');
    });
    tab.classList.add('active');
    tab.setAttribute('aria-selected', 'true');
    renderLayer(tab.dataset.layer);
  });
});

/* ── 4. Interactive custom/config.yml Builder ───────────────────────────── */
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

  const lines = [
    '---',
    '# custom/config.yml — Private Groundhog overlay',
    '',
    `claude_code_enabled: ${flags.claude_code_enabled}`,
    `antigravity_enabled: ${flags.antigravity_enabled}`,
    `codex_enabled: ${flags.codex_enabled}`,
    `agent_git_enabled: ${flags.agent_git_enabled}`,
    `agency_enabled: ${flags.agency_enabled}`,
    `remote_login_enabled: ${flags.remote_login_enabled}`,
  ];
  if (flags.remote_login_enabled) {
    lines.push(`mosh_enabled: ${flags.mosh_enabled}`);
  }
  lines.push(
    `yubikey_enabled: ${flags.yubikey_enabled}`,
    `immurok_enabled: ${flags.immurok_enabled}`,
  );

  if (flags.agent_git_enabled) {
    lines.push(
      '',
      '# Scoped GitHub App broker identity (replace with your App details):',
      'agent_git_app_id: "123456"',
      'agent_git_installation_id: "98765432"',
      'agent_git_bot_name: "your-org-agent[bot]"',
      'agent_git_bot_email: "123456+your-org-agent[bot]@users.noreply.github.com"',
      '',
      '# Per-repo merge policies (default: autonomous):',
      'agent_git_repo_policies:',
      '  your-org/sensitive-repo: human-review',
    );
  }

  if (flags.agency_enabled) {
    lines.push(
      '',
      'agency_repo_dir: "{{ home_dir }}/Code/projects/groundhog-agency"',
    );
  }

  if (flags.claude_code_enabled) {
    lines.push(
      '',
      '# Extra private directories blocked from Claude Code reads:',
      'claude_code_extra_deny:',
      '  - "Read(~/.work-secrets/**)"',
    );
  }

  lines.push(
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

document.querySelectorAll('.flag-toggle').forEach((t) => {
  t.addEventListener('change', updateYamlPreview);
});

/* ── Copy Helpers ───────────────────────────────────────────────────────── */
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
  if (out) copyText(out.textContent, e.target);
});

/* ── Boot ───────────────────────────────────────────────────────────────── */
initThreeScene();
initScrollReveals();
renderLayer('core');
updateYamlPreview();
mountDemos(document.getElementById('demo-root'), { copyText, prefersReducedMotion });
mountInfographic(document.getElementById('agency-infographic-root'), { prefersReducedMotion });
