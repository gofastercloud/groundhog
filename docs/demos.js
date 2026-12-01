// Groundhog Interactive Ghostty CLI Demos — hydrates #demo-root.
// Self-contained ES module with realistic human typing cadence, Braille spinners,
// live progress meters, Nushell syntax highlighting, interactive playback controls,
// clean cancellation tokens, and full prefers-reduced-motion support.

const BRAILLE_FRAMES = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏'];

const SPEED_MODES = [
  { id: '1x', label: '1x', mult: 1 },
  { id: '2x', label: '2x', mult: 2.25 },
  { id: 'instant', label: 'Instant', mult: Infinity },
];

const SCENES = {
  bootstrap: {
    label: '1. Bootstrap',
    title: 'nu · ~/groundhog',
    idlePrompt: '~/groundhog main > ',
    caption: 'Fresh Mac to hardened workstation in one repeatable pass',
    copy: [
      'git clone https://github.com/gofastercloud/groundhog.git ~/groundhog && cd ~/groundhog',
      './groundhog init-custom',
      'bash ansible/bootstrap.sh',
    ].join('\n'),
    steps: [
      {
        type: 'cmd',
        prompt: '~ > ',
        text: 'git clone https://github.com/gofastercloud/groundhog.git ~/groundhog && cd ~/groundhog',
      },
      {
        type: 'out',
        cls: 't-muted',
        text: "Cloning into '~/groundhog'... receiving objects: 100%, done.",
      },
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: './groundhog init-custom',
      },
      {
        type: 'out',
        cls: 't-ok',
        text: 'Initialised private overlay repo at ~/groundhog/custom (git-ignored by public core)',
      },
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: 'bash ansible/bootstrap.sh',
      },
      {
        type: 'spinner',
        pending: 'Bootstrapping Xcode CLT, Homebrew, GNU Stow & Ansible...',
        duration: 720,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-ok',
        doneText: 'Prerequisites ready · private overlay detected at ~/groundhog/custom',
        doneCls: 't-info',
      },
      {
        type: 'out',
        cls: 't-teal',
        text: 'Authenticating sudo once via visudo-validated /etc/sudoers.d/ ticket (Touch ID / Immurok)',
      },
      {
        type: 'spinner',
        pending: 'Applying Ansible roles (sudo, homebrew, dev_tools, sshd, agents)...',
        duration: 1150,
        progress: true,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-ok',
        doneText: 'TASK [sudo : Stage root-owned /usr/local/lib/pam/ + 4-tier sudo_local]        changed',
        doneCls: 't-ok',
      },
      {
        type: 'out',
        cls: 't-ok',
        text: 'TASK [sudo : Gate /etc/pam.d/authorization pam_immurok on strong-key proof]    ok',
      },
      {
        type: 'out',
        cls: 't-ok',
        text: 'TASK [dev_tools : Write 4-way 7-day cooldowns (uv, mise, npm & bun)]           changed',
      },
      {
        type: 'out',
        cls: 't-ok',
        text: 'TASK [macos_defaults : Deploy 050-hardening.conf (ML-KEM-768 PQC SSH)]         changed',
      },
      {
        type: 'out',
        cls: 't-ok',
        text: 'TASK [agents : Sync 3 canonical skill paths (~/.claude, ~/.gemini, ~/.agents)] changed',
      },
      {
        type: 'out',
        cls: 't-peach',
        text: 'PLAY RECAP  localhost: ok=124  changed=43  failed=0  (sudo ticket revoked · Tart VM verified)',
      },
    ],
  },

  agency: {
    label: '2. Agency Factory',
    title: 'nu · ~/Code/app (agency)',
    idlePrompt: '~/Code/app main > ',
    caption: 'Gated autonomous delivery: pick, pack, offline TDD, precheck, review, ship & retro',
    copy: [
      '/full-auto "Add OAuth token refresh with rotation"',
      'agency-ops pick --limit 3',
      'agency-ops ship 56',
      'agency-ops handoff',
    ].join('\n'),
    steps: [
      {
        type: 'cmd',
        prompt: 'claude > ',
        text: '/full-auto "Add OAuth token refresh with rotation"',
      },
      {
        type: 'out',
        cls: 't-teal',
        text: 'Spec #53 approved -> created 3 ready-for-agent tickets (#54, #55, #56)',
      },
      {
        type: 'cmd',
        prompt: '~/Code/app main > ',
        text: 'agency-ops pick --limit 3',
      },
      {
        type: 'out',
        cls: 't-info',
        text: 'Dispatched parallel worktrees: .worktrees/t-54, .worktrees/t-55, .worktrees/t-56',
      },
      {
        type: 'cmd',
        prompt: '.worktrees/t-56 > ',
        text: 'python3 .agents/repomap.py pack --budget 6000',
      },
      {
        type: 'spinner',
        pending: 'Packing ranked symbol graph & dependency context...',
        duration: 680,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-teal',
        doneText: 'repomap packed 14 modules (4,820 tokens) -> implementer running offline agent-box TDD',
        doneCls: 't-teal',
      },
      {
        type: 'cmd',
        prompt: '.worktrees/t-56 > ',
        text: 'python3 .agents/precheck.py --base main',
      },
      {
        type: 'spinner',
        pending: 'Running zero-token precheck (diff scope, secrets, lint, tests)...',
        duration: 820,
        progress: true,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-ok',
        doneText: 'precheck.py: PASS (0 secrets, 0 forbidden paths, 185 passed in agent-box)',
        doneCls: 't-ok',
      },
      {
        type: 'spinner',
        pending: 'Fresh-context reviewer auditing diff in .worktrees/review-t-56...',
        duration: 900,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-ok',
        doneText: 'reviewer verdict: APPROVE (clean scope, Australian spelling, WCAG AA verified)',
        doneCls: 't-ok',
      },
      {
        type: 'cmd',
        prompt: '~/Code/app main > ',
        text: 'agency-ops ship 56 --squash',
      },
      {
        type: 'spinner',
        pending: 'Minting 1h single-repo GitHub App token & squash-merging PR #61...',
        duration: 780,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-ok',
        doneText: 'agent-gh: PR #61 merged (label: agent-authored, policy: autonomous, check: verify)',
        doneCls: 't-ok',
      },
      {
        type: 'cmd',
        prompt: '~/Code/app main > ',
        text: '/retro && agency-ops handoff',
      },
      {
        type: 'out',
        cls: 't-peach',
        text: 'Logged 2 patterns to ~/.agency-kb (BM25) · wrote STATUS.md (28 lines) · ready for next session',
      },
    ],
  },

  agentic: {
    label: '3. Parallel & Sandbox',
    title: 'nu · ~/Code/app (gwt + agent-box)',
    idlePrompt: '~/Code/app-feat-auth-refresh > ',
    caption: 'Parallel agent worktrees (gwt + sesh) & hardened offline agent-box',
    copy: [
      'gwt add feat/auth-refresh --sesh',
      'gwt',
      'agent-box -- make verify',
    ].join('\n'),
    steps: [
      {
        type: 'cmd',
        prompt: '~/Code/app main > ',
        text: 'gwt add feat/auth-refresh --sesh',
      },
      {
        type: 'out',
        cls: 't-info',
        text: 'Preparing worktree (new branch feat/auth-refresh) -> ../app-feat-auth-refresh',
      },
      {
        type: 'out',
        cls: 't-teal',
        text: 'Copied .worktreeinclude entries -> attached tmux session app-feat-auth-refresh',
      },
      {
        type: 'cmd',
        prompt: '~/Code/app-feat-auth-refresh > ',
        text: 'gwt',
      },
      {
        type: 'out',
        cls: 't-muted',
        text: '0  ~/Code/app                    main               a1b2c3d',
      },
      {
        type: 'out',
        cls: 't-ok',
        text: '1  ~/Code/app-feat-auth-refresh  feat/auth-refresh  a1b2c3d  [active]',
      },
      {
        type: 'cmd',
        prompt: '~/Code/app-feat-auth-refresh > ',
        text: 'agent-box -- make verify',
      },
      {
        type: 'spinner',
        pending: 'Auto-starting OrbStack & mounting hardened agent-box container...',
        duration: 850,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-teal',
        doneText: 'agent-box: --user 1000:1000 --network=none --read-only --cap-drop=ALL',
        doneCls: 't-teal',
      },
      {
        type: 'out',
        cls: 't-info',
        text: 'Mounts: workspace :rw · .git :ro · sensitive host dirs blocked · --memory 4g --cpus 4',
      },
      {
        type: 'spinner',
        pending: 'Running offline make verify (ruff, ty, pytest, shellcheck)...',
        duration: 1050,
        progress: true,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-ok',
        doneText: 'pytest: 185 passed in 1.42s · test_setup.sh: 246+ checks green (zero network)',
        doneCls: 't-ok',
      },
    ],
  },

  pqc: {
    label: '4. PQC SSH & PAM',
    title: 'nu · ~/groundhog (pqc + pam)',
    idlePrompt: '~/groundhog main > ',
    caption: 'Secretive Secure Enclave, ML-KEM-768 PQC SSH, 4-tier PAM & signed Git commits',
    copy: [
      "ssh -vT git@github.com o+e>| rg 'kex:|Server accepts key|Hi '",
      'sudo -v',
      'git log -1 --show-signature',
    ].join('\n'),
    steps: [
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: "ssh -vT git@github.com o+e>| rg 'kex:|Server accepts key|Hi '",
      },
      {
        type: 'spinner',
        pending: 'Negotiating post-quantum key exchange & Secretive Secure Enclave...',
        duration: 740,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-teal',
        doneText: 'debug1: kex: algorithm: mlkem768x25519-sha256',
        doneCls: 't-teal',
      },
      {
        type: 'out',
        cls: 't-info',
        text: 'debug1: kex: cipher: chacha20-poly1305@openssh.com  MAC: <implicit>  ForwardAgent: no',
      },
      {
        type: 'out',
        cls: 't-peach',
        text: 'debug1: Server accepts key: ~/.ssh/id_secretive.pub ECDSA explicit agent',
      },
      {
        type: 'out',
        cls: 't-ok',
        text: 'Hi gofastercloud! Authenticated without any private key leaving Secure Enclave.',
      },
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: 'sudo -v',
      },
      {
        type: 'spinner',
        pending: 'Verifying 4-tier PAM (pam_reattach -> pam_immurok -> pam_u2f -> pam_tid)...',
        duration: 780,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-ok',
        doneText: 'PAM verified via /usr/local/lib/pam/ (UID 0) · Touch ID / Immurok approved',
        doneCls: 't-ok',
      },
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: 'git log -1 --show-signature',
      },
      {
        type: 'out',
        cls: 't-ok',
        text: 'Good "git" signature with ECDSA key (Secretive Secure Enclave · SHA256:9f4c...e21a)',
      },
    ],
  },

  'install-app': {
    label: '5. Agent Skill',
    title: 'nu · ~/groundhog (skill)',
    idlePrompt: '~/groundhog main > ',
    caption: 'Coding agent loads skills/groundhog/SKILL.md and applies changes declaratively',
    copy: [
      './groundhog check --tags "homebrew,dock"',
      './groundhog ansible --tags "homebrew,dock"',
      'make verify',
    ].join('\n'),
    steps: [
      {
        type: 'cmd',
        prompt: 'agent > ',
        text: 'read skills/groundhog/SKILL.md',
      },
      {
        type: 'out',
        cls: 't-peach',
        text: 'Loaded skill: groundhog (synced across ~/.claude, ~/.gemini/config & ~/.agents)',
      },
      {
        type: 'out',
        cls: 't-info',
        text: 'Decision rule -> brew "watchexec" belongs in homebrew/.Brewfile (public core)',
      },
      {
        type: 'out',
        cls: 't-info',
        text: 'Decision rule -> cask "linear-linear" belongs in custom/Brewfile + custom/config.yml',
      },
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: './groundhog check --tags "homebrew,dock"',
      },
      {
        type: 'out',
        cls: 't-teal',
        text: 'Dry-run (--check --diff): +1 core formula, +1 custom cask, +1 Dock item',
      },
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: './groundhog ansible --tags "homebrew,dock"',
      },
      {
        type: 'spinner',
        pending: 'Applying Homebrew & Dock roles with single sudo auth...',
        duration: 860,
        progress: true,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-ok',
        doneText: 'TASK [homebrew + dock] changed: watchexec, linear-linear, +Linear.app',
        doneCls: 't-ok',
      },
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: 'make verify',
      },
      {
        type: 'spinner',
        pending: 'Running gitleaks, shellcheck, yamllint, ruff, ty, pytest & test_setup.sh...',
        duration: 940,
        progress: true,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-ok',
        doneText: 'make verify: all checks passed (185+ pytest, 246+ shell, 0 personal data leaked)',
        doneCls: 't-peach',
      },
    ],
  },

  adopt: {
    label: '6. Adopt Mac',
    title: 'nu · ~/groundhog (adopt)',
    idlePrompt: '~/groundhog main > ',
    caption: 'Adopt Groundhog on an existing Mac with secret scanning & reversible snapshots',
    copy: [
      './groundhog adopt',
      './groundhog adopt --apply',
      './groundhog clean --restore',
    ].join('\n'),
    steps: [
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: './groundhog adopt',
      },
      {
        type: 'spinner',
        pending: 'Auditing existing dotfiles, Homebrew packages, Dock & scanning for secrets...',
        duration: 880,
        progress: true,
        doneBadge: '✓',
        doneBadgeCls: 't-badge-teal',
        doneText: 'Groundhog Adopt — Dry-Run Audit complete (zero files modified)',
        doneCls: 't-info',
      },
      {
        type: 'out',
        cls: 't-info',
        text: '  Conflicting dotfiles to back up: 4 (~/.zshrc, ~/.gitconfig, ~/.ssh/config, ~/.tmux.conf)',
      },
      {
        type: 'out',
        cls: 't-teal',
        text: '  Extra Homebrew & VS Code entries -> custom/Brewfile: 19',
      },
      {
        type: 'out',
        cls: 't-teal',
        text: '  Current Dock applications        -> custom/config.yml: 11',
      },
      {
        type: 'out',
        cls: 't-warn',
        text: '  WARNING: ~/.zshrc:42 matches a secret/token assignment (quarantined — will NOT be copied)',
      },
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: './groundhog adopt --apply',
      },
      {
        type: 'out',
        cls: 't-ok',
        text: 'Snapshot saved: ~/.backups/groundhog-adopt-20261201-180000 (mode 0700, manifest.json)',
      },
      {
        type: 'out',
        cls: 't-ok',
        text: 'Adopted: custom/Brewfile (+19), custom/config.yml (dock_apps: 11), custom/gitconfig',
      },
      {
        type: 'cmd',
        prompt: '~/groundhog main > ',
        text: './groundhog clean --restore',
      },
      {
        type: 'out',
        cls: 't-muted',
        text: 'Verified rollback manifest (4 files restored cleanly · zero orphaned symlinks)',
      },
    ],
  },
};

/* ── Nushell / Ghostty Safe DOM Syntax Highlighter ──────────────────────── */
const COMMAND_TOKEN_RE = /("(?:\\.|[^"])*"|'(?:\\.|[^'])*'|\s+|o\+e>\||&&|\|\||\|)/g;

function classifyToken(token, state) {
  if (/^\s+$/.test(token)) return null;
  if (token === 'o+e>|' || token === '|' || token === '&&' || token === '||' || token === '--') {
    if (token === '&&' || token === '||' || token === '|' || token === 'o+e>|') {
      state.expectBin = true;
      state.expectSub = false;
    }
    return 'tok-op';
  }
  if ((token.startsWith('"') && token.endsWith('"')) || (token.startsWith("'") && token.endsWith("'"))) {
    state.expectSub = false;
    return 'tok-str';
  }
  if (state.expectBin) {
    state.expectBin = false;
    state.expectSub = true;
    return 'tok-bin';
  }
  if (token.startsWith('-')) {
    state.expectSub = false;
    return 'tok-flag';
  }
  if (
    token.startsWith('~/') ||
    token.startsWith('./') ||
    token.startsWith('../') ||
    token.startsWith('/') ||
    token.startsWith('https://') ||
    token.includes('@') ||
    (token.includes('/') && !token.startsWith('--')) ||
    token.endsWith('.sh') ||
    token.endsWith('.py') ||
    token.endsWith('.md')
  ) {
    state.expectSub = false;
    return 'tok-path';
  }
  if (state.expectSub) {
    state.expectSub = false;
    return 'tok-sub';
  }
  return 'tok-arg';
}

function renderHighlightedCommand(container, text) {
  container.textContent = '';
  const parts = text.split(COMMAND_TOKEN_RE).filter((part) => part.length > 0);
  const state = { expectBin: true, expectSub: false };
  const frag = document.createDocumentFragment();

  for (const part of parts) {
    const cls = classifyToken(part, state);
    if (!cls) {
      frag.appendChild(document.createTextNode(part));
    } else {
      const span = document.createElement('span');
      span.className = cls;
      span.textContent = part;
      frag.appendChild(span);
    }
  }
  container.appendChild(frag);
}

/* ── Human-Like Per-Character Cadence ───────────────────────────────────── */
function charDelayMs(ch, prevCh, nextCh) {
  let base = 24 + (Math.random() * 16 - 6);
  if (ch === ' ') base += 16;
  if (ch === '-' && nextCh === '-') base += 28;
  if (ch === '|' || prevCh === '|') base += 34;
  if (ch === '/' || ch === ':') base += 10;
  if (Math.random() < 0.055) base += 42;
  return Math.max(10, base);
}

function formatProgressBar(fraction) {
  const width = 12;
  const clamped = Math.max(0, Math.min(1, fraction));
  const filled = Math.round(clamped * width);
  const pct = String(Math.round(clamped * 100)).padStart(3, ' ');
  return `[${'█'.repeat(filled)}${'░'.repeat(width - filled)}] ${pct}%`;
}

/* ── Main Mount Entrypoint ──────────────────────────────────────────────── */
export function mountDemos(root, { copyText, prefersReducedMotion = false } = {}) {
  if (!root) return;

  const sceneKeys = Object.keys(SCENES);
  const tabsHtml = sceneKeys
    .map(
      (key, idx) =>
        `<button class="demo-tab${idx === 0 ? ' active' : ''}" type="button" role="tab" aria-selected="${idx === 0}" data-scene="${key}">${SCENES[key].label}</button>`,
    )
    .join('');

  root.innerHTML = `
    <div class="demo-shell" data-state="playing" tabindex="0" aria-label="Interactive Ghostty CLI demos">
      <div class="demo-chrome">
        <div class="demo-chrome-left">
          <span class="demo-dots" aria-hidden="true">
            <span class="demo-dot"></span>
            <span class="demo-dot"></span>
            <span class="demo-dot"></span>
          </span>
          <span class="demo-title"><strong>ghostty</strong><span class="demo-title-detail"> — <span data-role="title">${SCENES.bootstrap.title}</span></span></span>
        </div>
        <div class="demo-status">
          <span class="demo-status-dot" aria-hidden="true"></span>
          <span data-role="status-label">playing</span>
          <span class="demo-step-counter" data-role="step-counter">step 0 / ${SCENES.bootstrap.steps.length}</span>
        </div>
      </div>
      <div class="demo-progress-track" aria-hidden="true">
        <div class="demo-progress-fill" data-role="progress"></div>
      </div>
      <div class="demo-bar">
        <div class="demo-tabs" role="tablist" aria-label="CLI walkthrough scenes">${tabsHtml}</div>
        <div class="demo-controls">
          <button class="demo-ctrl" type="button" data-action="toggle-play" aria-pressed="false" title="Pause or resume playback (Space)">❚❚ Pause</button>
          <button class="demo-ctrl" type="button" data-action="step" title="Advance one step">Step →</button>
          <button class="demo-ctrl" type="button" data-action="speed" title="Cycle playback speed (1x, 2x, Instant)">1x</button>
          <button class="demo-ctrl" type="button" data-action="replay" title="Replay current scene">↺ Replay</button>
        </div>
      </div>
      <div class="demo-body" data-role="output" aria-live="polite"></div>
      <div class="demo-footer">
        <div class="demo-footer-meta">
          <span class="demo-hint" data-role="caption">${SCENES.bootstrap.caption}</span>
          <span class="demo-kbd-hint">1–6 scenes · Space play/pause</span>
        </div>
        <button class="copy-btn" type="button" data-action="copy">Copy commands</button>
      </div>
    </div>
  `;

  const shell = root.querySelector('.demo-shell');
  const out = root.querySelector('[data-role="output"]');
  const titleEl = root.querySelector('[data-role="title"]');
  const captionEl = root.querySelector('[data-role="caption"]');
  const statusLabelEl = root.querySelector('[data-role="status-label"]');
  const stepCounterEl = root.querySelector('[data-role="step-counter"]');
  const progressFillEl = root.querySelector('[data-role="progress"]');
  const playBtn = root.querySelector('[data-action="toggle-play"]');
  const stepBtn = root.querySelector('[data-action="step"]');
  const speedBtn = root.querySelector('[data-action="speed"]');
  const replayBtn = root.querySelector('[data-action="replay"]');
  const copyBtn = root.querySelector('[data-action="copy"]');
  const tabBtns = Array.from(root.querySelectorAll('.demo-tab'));

  let currentScene = 'bootstrap';
  let speedIdx = prefersReducedMotion ? 2 : 0;
  let playToken = 0;
  let isPaused = false;
  let isDone = false;
  let stepBudget = 0;
  let hasStarted = false;

  // Track wake-up callbacks so pausing, stepping, speed changes, and tab switches react instantly.
  let resumeWaiters = [];
  function notifyWaiters() {
    const callbacks = resumeWaiters;
    resumeWaiters = [];
    callbacks.forEach((fn) => fn());
  }

  function currentSpeed() {
    if (prefersReducedMotion) return SPEED_MODES[2];
    return SPEED_MODES[speedIdx];
  }

  function isInstant() {
    return prefersReducedMotion || currentSpeed().id === 'instant';
  }

  function updateChromeState() {
    const state = isDone ? 'done' : isPaused ? 'paused' : 'playing';
    shell.dataset.state = state;
    shell.dataset.instant = String(isInstant());
    if (statusLabelEl) statusLabelEl.textContent = state;
    if (playBtn) {
      if (isDone) {
        playBtn.textContent = '▶ Play';
        playBtn.setAttribute('aria-pressed', 'false');
      } else if (isPaused) {
        playBtn.textContent = '▶ Play';
        playBtn.setAttribute('aria-pressed', 'true');
      } else {
        playBtn.textContent = '❚❚ Pause';
        playBtn.setAttribute('aria-pressed', 'false');
      }
    }
    if (speedBtn) {
      const mode = currentSpeed();
      speedBtn.textContent = mode.label;
      speedBtn.classList.toggle('is-active', mode.id !== '1x');
    }
  }

  function updateProgress(completedSteps, totalSteps) {
    if (stepCounterEl) {
      stepCounterEl.textContent = `step ${completedSteps} / ${totalSteps}`;
    }
    if (progressFillEl) {
      const pct = totalSteps > 0 ? Math.round((completedSteps / totalSteps) * 100) : 0;
      progressFillEl.style.width = `${pct}%`;
    }
  }

  async function waitWhilePaused(myToken) {
    while (isPaused && stepBudget <= 0) {
      if (playToken !== myToken) return false;
      await new Promise((resolve) => {
        resumeWaiters.push(resolve);
      });
    }
    return playToken === myToken;
  }

  async function waitMs(ms, myToken) {
    if (playToken !== myToken) return false;
    if (isInstant() || ms <= 0) return true;

    const scaled = Math.max(8, Math.round(ms / currentSpeed().mult));
    let elapsed = 0;
    const slice = 40;

    while (elapsed < scaled) {
      if (playToken !== myToken) return false;
      if (isInstant()) return true;
      if (isPaused && stepBudget <= 0) {
        const ok = await waitWhilePaused(myToken);
        if (!ok) return false;
        if (isInstant()) return true;
      }
      const chunk = Math.min(slice, scaled - elapsed);
      await new Promise((resolve) => {
        const timer = setTimeout(() => {
          resumeWaiters = resumeWaiters.filter((fn) => fn !== wake);
          resolve();
        }, chunk);
        const wake = () => {
          clearTimeout(timer);
          resolve();
        };
        resumeWaiters.push(wake);
      });
      elapsed += chunk;
    }
    return playToken === myToken;
  }

  function appendIdlePrompt(scene) {
    const idleLine = document.createElement('div');
    idleLine.className = 't-line t-line-cmd';
    const promptSpan = document.createElement('span');
    promptSpan.className = 't-prompt';
    promptSpan.textContent = scene.idlePrompt || '> ';
    const cursor = document.createElement('span');
    cursor.className = 't-cursor';
    cursor.setAttribute('aria-hidden', 'true');
    idleLine.append(promptSpan, cursor);
    out.appendChild(idleLine);
    out.scrollTop = out.scrollHeight;
  }

  async function renderStep(step, myToken) {
    const line = document.createElement('div');
    line.className = 't-line';

    if (step.type === 'cmd') {
      line.classList.add('t-line-cmd');
      const promptSpan = document.createElement('span');
      promptSpan.className = 't-prompt';
      promptSpan.textContent = step.prompt;
      const cmdSpan = document.createElement('span');
      cmdSpan.className = 't-cmd';
      const cursor = document.createElement('span');
      cursor.className = 't-cursor is-typing';
      cursor.setAttribute('aria-hidden', 'true');
      line.append(promptSpan, cmdSpan, cursor);
      out.appendChild(line);

      if (isInstant()) {
        renderHighlightedCommand(cmdSpan, step.text);
        cursor.remove();
      } else {
        let typed = '';
        for (let i = 0; i < step.text.length; i += 1) {
          if (playToken !== myToken) return false;
          if (isInstant()) {
            renderHighlightedCommand(cmdSpan, step.text);
            break;
          }
          const ch = step.text[i];
          typed += ch;
          renderHighlightedCommand(cmdSpan, typed);
          out.scrollTop = out.scrollHeight;
          const ok = await waitMs(charDelayMs(ch, step.text[i - 1], step.text[i + 1]), myToken);
          if (!ok) return false;
        }
        // Brief prompt-submit beat before pressing Enter
        cursor.classList.remove('is-typing');
        const beatOk = await waitMs(210, myToken);
        if (!beatOk) return false;
        cursor.remove();
      }
      out.scrollTop = out.scrollHeight;
      return true;
    }

    if (step.type === 'spinner') {
      if (isInstant()) {
        line.classList.add(step.doneCls || 't-ok');
        if (step.doneBadge) {
          const badge = document.createElement('span');
          badge.className = step.doneBadgeCls || 't-badge-ok';
          badge.textContent = `${step.doneBadge} `;
          line.appendChild(badge);
        }
        line.appendChild(document.createTextNode(step.doneText));
        out.appendChild(line);
        out.scrollTop = out.scrollHeight;
        return true;
      }

      const glyph = document.createElement('span');
      glyph.className = 't-spinner-glyph';
      glyph.textContent = BRAILLE_FRAMES[0];
      const msg = document.createElement('span');
      msg.className = 't-muted';
      msg.textContent = ` ${step.pending}`;
      const meter = step.progress ? document.createElement('span') : null;
      if (meter) {
        meter.className = 't-meter';
        meter.textContent = `  ${formatProgressBar(0)}`;
      }
      line.append(glyph, msg);
      if (meter) line.appendChild(meter);
      out.appendChild(line);
      out.scrollTop = out.scrollHeight;

      const totalDuration = step.duration || 800;
      const frameStep = 80;
      const frames = Math.max(4, Math.round(totalDuration / frameStep));
      for (let f = 0; f < frames; f += 1) {
        if (playToken !== myToken) return false;
        if (isInstant()) break;
        glyph.textContent = BRAILLE_FRAMES[f % BRAILLE_FRAMES.length];
        if (meter) {
          meter.textContent = `  ${formatProgressBar((f + 1) / frames)}`;
        }
        const ok = await waitMs(frameStep, myToken);
        if (!ok) return false;
      }

      if (playToken !== myToken) return false;
      line.textContent = '';
      line.className = `t-line ${step.doneCls || 't-ok'}`;
      if (step.doneBadge) {
        const badge = document.createElement('span');
        badge.className = step.doneBadgeCls || 't-badge-ok';
        badge.textContent = `${step.doneBadge} `;
        line.appendChild(badge);
      }
      line.appendChild(document.createTextNode(step.doneText));
      out.scrollTop = out.scrollHeight;
      return waitMs(110, myToken);
    }

    // Standard output line
    line.classList.add(step.cls || 't-muted');
    line.textContent = step.text;
    out.appendChild(line);
    out.scrollTop = out.scrollHeight;
    return waitMs(115, myToken);
  }

  async function runScene(name, { startPaused = false, initialStepBudget = 0 } = {}) {
    const scene = SCENES[name];
    if (!scene || !out) return;

    currentScene = name;
    const myToken = ++playToken;
    isPaused = startPaused;
    isDone = false;
    stepBudget = initialStepBudget;
    notifyWaiters();

    out.textContent = '';
    if (titleEl) titleEl.textContent = scene.title;
    if (captionEl) captionEl.textContent = scene.caption;
    updateProgress(0, scene.steps.length);
    updateChromeState();

    for (let idx = 0; idx < scene.steps.length; idx += 1) {
      if (playToken !== myToken) return;

      if (isPaused && stepBudget <= 0) {
        const resumed = await waitWhilePaused(myToken);
        if (!resumed) return;
      }

      const consumingStep = isPaused && stepBudget > 0;
      const ok = await renderStep(scene.steps[idx], myToken);
      if (!ok || playToken !== myToken) return;

      updateProgress(idx + 1, scene.steps.length);

      if (consumingStep) {
        stepBudget = Math.max(0, stepBudget - 1);
      }
    }

    if (playToken !== myToken) return;
    appendIdlePrompt(scene);
    isDone = true;
    isPaused = false;
    stepBudget = 0;
    updateChromeState();
  }

  function selectScene(name, options) {
    if (!SCENES[name]) return;
    tabBtns.forEach((btn) => {
      const active = btn.dataset.scene === name;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', String(active));
    });
    hasStarted = true;
    runScene(name, options);
  }

  function togglePlayPause() {
    if (isDone) {
      runScene(currentScene);
      return;
    }
    isPaused = !isPaused;
    if (!isPaused) stepBudget = 0;
    updateChromeState();
    notifyWaiters();
  }

  function handleStepNext() {
    if (isDone) {
      runScene(currentScene, { startPaused: true, initialStepBudget: 1 });
      return;
    }
    isPaused = true;
    stepBudget += 1;
    updateChromeState();
    notifyWaiters();
  }

  function cycleSpeed() {
    if (prefersReducedMotion) return;
    speedIdx = (speedIdx + 1) % SPEED_MODES.length;
    updateChromeState();
    notifyWaiters();
  }

  async function fallbackCopy(text, btn) {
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

  /* ── Event Wiring ─────────────────────────────────────────────────────── */
  tabBtns.forEach((btn) => {
    btn.addEventListener('click', () => selectScene(btn.dataset.scene));
  });

  playBtn?.addEventListener('click', togglePlayPause);
  stepBtn?.addEventListener('click', handleStepNext);
  speedBtn?.addEventListener('click', cycleSpeed);
  replayBtn?.addEventListener('click', () => runScene(currentScene));

  copyBtn?.addEventListener('click', () => {
    const text = SCENES[currentScene]?.copy || '';
    if (copyText) {
      copyText(text, copyBtn);
    } else {
      fallbackCopy(text, copyBtn);
    }
  });

  // Keyboard shortcuts when focused inside #demo / .demo-shell
  const demoSection = document.getElementById('demo') || root;
  demoSection.addEventListener('keydown', (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key >= '1' && e.key <= String(sceneKeys.length)) {
      const idx = Number(e.key) - 1;
      if (sceneKeys[idx]) {
        e.preventDefault();
        selectScene(sceneKeys[idx]);
      }
      return;
    }
    if (e.code === 'Space') {
      const tag = e.target?.tagName;
      if (tag === 'BUTTON' || tag === 'A' || tag === 'INPUT' || tag === 'TEXTAREA') return;
      e.preventDefault();
      togglePlayPause();
    }
  });

  // External scene jump (CustomEvent + #watch-agent-install anchor/button)
  window.addEventListener('groundhog:select-scene', (e) => {
    if (e.detail?.scene) selectScene(e.detail.scene);
  });

  const watchAgentInstall = document.getElementById('watch-agent-install');
  watchAgentInstall?.addEventListener('click', (e) => {
    e.preventDefault();
    const target = document.getElementById('demo') || root;
    target.scrollIntoView({ behavior: prefersReducedMotion ? 'auto' : 'smooth' });
    selectScene('install-app');
  });

  // Auto-start when #demo scrolls into view (with immediate fallback)
  updateChromeState();
  const startOnce = () => {
    if (hasStarted) return;
    hasStarted = true;
    runScene(currentScene);
  };

  if (prefersReducedMotion || !('IntersectionObserver' in window)) {
    startOnce();
  } else {
    const rect = demoSection.getBoundingClientRect();
    if (rect.top < window.innerHeight * 0.95 && rect.bottom > 0) {
      startOnce();
    } else {
      const observer = new IntersectionObserver(
        (entries) => {
          if (entries.some((entry) => entry.isIntersecting)) {
            observer.disconnect();
            startOnce();
          }
        },
        { threshold: 0.12 },
      );
      observer.observe(demoSection);
    }
  }
}
