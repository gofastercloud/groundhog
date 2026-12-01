// Groundhog CLI Demo Starter Module — hydrates #demo-root.
// Self-contained ES module so future demo upgrades drop in cleanly.

const SCENES = {
  bootstrap: {
    label: '1. Bootstrap',
    caption: 'Fresh Mac to hardened workstation in one pass',
    copy: 'git clone https://github.com/gofastercloud/groundhog.git ~/groundhog\ncd ~/groundhog\n./groundhog init-custom\nbash ansible/bootstrap.sh',
    steps: [
      { type: 'cmd', prompt: '> ', text: 'git clone https://github.com/gofastercloud/groundhog.git ~/groundhog && cd ~/groundhog' },
      { type: 'out', cls: 't-muted', text: 'Cloning into groundhog... done.' },
      { type: 'cmd', prompt: '> ', text: './groundhog init-custom' },
      { type: 'out', cls: 't-ok', text: 'Initialised private overlay repo at: ~/groundhog/custom' },
      { type: 'cmd', prompt: '> ', text: 'bash ansible/bootstrap.sh' },
      { type: 'out', cls: 't-info', text: '==> Ensuring Xcode CLT, Homebrew, GNU Stow & Ansible... ok' },
      { type: 'out', cls: 't-info', text: '==> Overlay detected: ~/groundhog/custom' },
      { type: 'out', cls: 't-teal', text: 'Authenticating sudo once in /etc/sudoers.d/ (Touch ID / Immurok)' },
      { type: 'out', cls: 't-ok', text: 'TASK [sudo : Stage root-owned /usr/local/lib/pam/ + 4-tier sudo_local]     changed' },
      { type: 'out', cls: 't-ok', text: 'TASK [sudo : Gate /etc/pam.d/authorization pam_immurok on strong-auth key]  ok' },
      { type: 'out', cls: 't-ok', text: 'TASK [homebrew : Install core + custom Brewfiles & VS Code extensions]      changed' },
      { type: 'out', cls: 't-ok', text: 'TASK [dev_tools : Write 7-day cooldowns for uv, mise, npm & bun]            changed' },
      { type: 'out', cls: 't-ok', text: 'TASK [macos_defaults : Harden sshd (050-hardening.conf, ML-KEM-768 PQC)]    changed' },
      { type: 'out', cls: 't-ok', text: 'TASK [agents : Sync 3 canonical skill paths (~/.claude, ~/.gemini, ~/.agents)] changed' },
      { type: 'out', cls: 't-peach', text: 'PLAY RECAP  localhost: ok=124  changed=43  failed=0  (sudo ticket revoked)' },
    ],
  },
  agentic: {
    label: '2. Parallel Agents',
    caption: 'Parallel agent worktrees (gwt + sesh) & hardened offline agent-box',
    copy: 'gwt add feat/auth-refresh --sesh\nagent-box -- make verify',
    steps: [
      { type: 'cmd', prompt: '~/Code/app main > ', text: 'gwt add feat/auth-refresh --sesh' },
      { type: 'out', cls: 't-info', text: 'Preparing worktree (new branch feat/auth-refresh) -> ../app-feat-auth-refresh' },
      { type: 'out', cls: 't-teal', text: 'Copied .worktreeinclude entries -> attached tmux session app-feat-auth-refresh' },
      { type: 'cmd', prompt: '~/Code/app-feat-auth-refresh > ', text: 'gwt' },
      { type: 'out', cls: 't-muted', text: '0  ~/Code/app                    main               a1b2c3d' },
      { type: 'out', cls: 't-ok', text: '1  ~/Code/app-feat-auth-refresh  feat/auth-refresh  a1b2c3d' },
      { type: 'cmd', prompt: '~/Code/app-feat-auth-refresh > ', text: 'agent-box -- make verify' },
      { type: 'out', cls: 't-teal', text: 'agent-box: groundhog-agent-box:latest [--user 1000:1000 --network=none --read-only]' },
      { type: 'out', cls: 't-ok', text: '--cap-drop=ALL  .git mounted :ro  sensitive host dirs blocked  --memory 4g --cpus 4' },
      { type: 'out', cls: 't-ok', text: 'All checks passed! 185+ pytest cases & 246+ shell checks green.' },
    ],
  },
  pqc: {
    label: '3. PQC SSH',
    caption: 'Hardware-bound Secretive Secure Enclave auth + NIST ML-KEM-768 PQC handshake',
    copy: "ssh -vT git@github.com o+e>| rg 'kex:|Server accepts key|Hi '",
    steps: [
      { type: 'cmd', prompt: '~/groundhog main > ', text: "ssh -vT git@github.com o+e>| rg 'kex:|Server accepts key|Hi '" },
      { type: 'out', cls: 't-teal', text: 'debug1: kex: algorithm: mlkem768x25519-sha256' },
      { type: 'out', cls: 't-info', text: 'debug1: kex: host key algorithm: ssh-ed25519' },
      { type: 'out', cls: 't-info', text: 'debug1: kex: server->client cipher: chacha20-poly1305@openssh.com MAC: <implicit>' },
      { type: 'out', cls: 't-info', text: 'debug1: kex: client->server cipher: chacha20-poly1305@openssh.com MAC: <implicit>' },
      { type: 'out', cls: 't-peach', text: 'debug1: Server accepts key: ~/.ssh/id_secretive.pub ECDSA explicit agent' },
      { type: 'out', cls: 't-ok', text: 'Hi gofastercloud! Authenticated without private key leaving Secure Enclave.' },
      { type: 'cmd', prompt: '~/groundhog main > ', text: 'git log -1 --show-signature' },
      { type: 'out', cls: 't-ok', text: 'Good "git" signature with ECDSA key (Secretive Secure Enclave)' },
    ],
  },
  'install-app': {
    label: '4. Agent Skill',
    caption: 'Coding agent loads skills/groundhog/SKILL.md to install packages declaratively',
    copy: './groundhog check --tags "homebrew,dock"\n./groundhog ansible --tags "homebrew,dock"\nmake verify',
    steps: [
      { type: 'cmd', prompt: 'agent > ', text: 'read skills/groundhog/SKILL.md' },
      { type: 'out', cls: 't-peach', text: 'Loaded skill: groundhog (linked in ~/.claude, ~/.gemini/config & ~/.agents)' },
      { type: 'out', cls: 't-info', text: 'Routing: brew "watchexec" -> homebrew/.Brewfile (public core)' },
      { type: 'out', cls: 't-info', text: 'Routing: cask "linear-linear" -> custom/Brewfile + custom/config.yml (dock_apps)' },
      { type: 'cmd', prompt: '~/groundhog > ', text: './groundhog check --tags "homebrew,dock"' },
      { type: 'out', cls: 't-teal', text: 'Dry-run (--check --diff): +1 core formula, +1 custom cask, +1 Dock item' },
      { type: 'cmd', prompt: '~/groundhog > ', text: './groundhog ansible --tags "homebrew,dock"' },
      { type: 'out', cls: 't-ok', text: 'TASK [homebrew : Install core + custom Brewfiles]  changed (watchexec, linear-linear)' },
      { type: 'out', cls: 't-ok', text: 'TASK [dock : Configure Dock items]                 changed (+Linear.app)' },
      { type: 'cmd', prompt: '~/groundhog > ', text: 'make verify' },
      { type: 'out', cls: 't-ok', text: 'gitleaks · shellcheck · yamllint · ruff · ty · pytest (185+ passed) · test_setup.sh (246+)' },
      { type: 'out', cls: 't-peach', text: 'make verify: all checks passed (zero personal data leaked)' },
    ],
  },
  agency: {
    label: '5. Agency',
    caption: 'Gated autonomous software factory across Claude Code, Antigravity & Codex',
    copy: 'agency-install ~/Code/app --required-check verify --ship\nagency-dash up --vendor claude',
    steps: [
      { type: 'cmd', prompt: '~/Code/app main > ', text: 'agency-install ~/Code/app --required-check verify --ship' },
      { type: 'out', cls: 't-info', text: 'wrote: .agents/{orchestrator,roles,skills,ops.py}, .claude/{agents,hooks,settings.json}, AGENTS.md' },
      { type: 'out', cls: 't-teal', text: 'repo: gofastercloud/app (policy: autonomous, required-check: verify, allow_auto_merge: true)' },
      { type: 'out', cls: 't-ok', text: 'ok: agent-gh verified 1-hour single-repo GitHub App token for gofastercloud/app' },
      { type: 'out', cls: 't-ok', text: '5 wrappers ready: agency-install, agency-dash, agency-gtq, agency-report, agency-kb' },
      { type: 'out', cls: 't-ok', text: 'created ruleset main-autonomous (PR + signed commits + required check: verify)' },
      { type: 'cmd', prompt: '~/Code/app main > ', text: 'agency-dash up --vendor claude' },
      { type: 'out', cls: 't-ok', text: 'Ready! /spec -> /next-all -> offline agent-box TDD -> fresh-context reviewer -> /retro' },
      { type: 'cmd', prompt: '~/Code/app main > ', text: 'agency-kb search "pam strong-key" --top 3' },
      { type: 'out', cls: 't-teal', text: '[pattern] Gate /etc/pam.d/authorization on strong-key proof  (score 4.91)' },
    ],
  },
  adopt: {
    label: '6. Adopt Mac',
    caption: 'Adopt Groundhog on an existing Mac with backup manifest & secret scan',
    copy: './groundhog adopt\n./groundhog adopt --apply\n./groundhog clean --restore',
    steps: [
      { type: 'cmd', prompt: '~/groundhog main > ', text: './groundhog adopt' },
      { type: 'out', cls: 't-info', text: 'Groundhog Adopt — Dry-Run Audit (no files modified)' },
      { type: 'out', cls: 't-info', text: '  Conflicting dotfiles to back up: 4 (~/.zshrc, ~/.gitconfig, ~/.ssh/config, ~/.tmux.conf)' },
      { type: 'out', cls: 't-teal', text: '  Extra Homebrew/VS Code entries -> custom/Brewfile: 19' },
      { type: 'out', cls: 't-teal', text: '  Current Dock apps -> custom/config.yml:            11' },
      { type: 'out', cls: 't-peach', text: '  WARNING: ~/.zshrc:42 looks like a secret/token assignment (will NOT be copied)' },
      { type: 'cmd', prompt: '~/groundhog main > ', text: './groundhog adopt --apply' },
      { type: 'out', cls: 't-ok', text: 'Snapshot saved to: ~/.backups/groundhog-adopt-20261201-180000 (mode 0700, manifest.json)' },
      { type: 'out', cls: 't-ok', text: '  adopted: custom/Brewfile (+19), custom/config.yml (dock_apps: 11), custom/gitconfig' },
      { type: 'out', cls: 't-muted', text: 'Roll back any time: ./groundhog clean --restore' },
    ],
  },
};

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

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
    <div class="demo-shell">
      <div class="demo-bar">
        <div class="demo-tabs" role="tablist" aria-label="CLI walkthrough scenes">${tabsHtml}</div>
        <div class="demo-controls">
          <button class="demo-ctrl" type="button" data-action="speed" title="Toggle playback speed">1x</button>
          <button class="demo-ctrl" type="button" data-action="replay" title="Replay animation">Replay</button>
        </div>
      </div>
      <div class="demo-body" data-role="output" aria-live="polite"></div>
      <div class="demo-footer">
        <span class="demo-hint" data-role="caption">Ghostty · Nushell · oh-my-posh · Catppuccin Mocha</span>
        <button class="copy-btn" type="button" data-action="copy">Copy commands</button>
      </div>
    </div>
  `;

  const out = root.querySelector('[data-role="output"]');
  const caption = root.querySelector('[data-role="caption"]');
  const speedBtn = root.querySelector('[data-action="speed"]');
  const replayBtn = root.querySelector('[data-action="replay"]');
  const copyBtn = root.querySelector('[data-action="copy"]');
  const tabBtns = Array.from(root.querySelectorAll('.demo-tab'));

  let currentScene = 'bootstrap';
  let speedMult = 1;
  let playToken = 0;

  async function runScene(name) {
    const scene = SCENES[name];
    if (!scene || !out) return;
    currentScene = name;
    const myToken = ++playToken;

    out.innerHTML = '';
    if (caption) caption.textContent = scene.caption;

    for (const step of scene.steps) {
      if (playToken !== myToken) return;
      const line = document.createElement('div');
      line.className = 't-line';

      if (step.type === 'cmd') {
        const promptSpan = document.createElement('span');
        promptSpan.className = 't-prompt';
        promptSpan.textContent = step.prompt;
        const cmdSpan = document.createElement('span');
        cmdSpan.className = 't-cmd';
        const cursor = document.createElement('span');
        cursor.className = 't-cursor';
        line.append(promptSpan, cmdSpan, cursor);
        out.appendChild(line);

        if (prefersReducedMotion) {
          cmdSpan.textContent = step.text;
        } else {
          for (const ch of step.text) {
            if (playToken !== myToken) return;
            cmdSpan.textContent += ch;
            out.scrollTop = out.scrollHeight;
            await sleep(14 / speedMult);
          }
        }
        cursor.remove();
        await sleep((prefersReducedMotion ? 0 : 140) / speedMult);
      } else {
        line.classList.add(step.cls || 't-muted');
        line.textContent = step.text;
        out.appendChild(line);
        out.scrollTop = out.scrollHeight;
        await sleep((prefersReducedMotion ? 0 : 110) / speedMult);
      }
    }
  }

  function selectScene(name) {
    if (!SCENES[name]) return;
    tabBtns.forEach((btn) => {
      const active = btn.dataset.scene === name;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-selected', String(active));
    });
    runScene(name);
  }

  tabBtns.forEach((btn) => {
    btn.addEventListener('click', () => selectScene(btn.dataset.scene));
  });

  replayBtn?.addEventListener('click', () => runScene(currentScene));
  speedBtn?.addEventListener('click', () => {
    speedMult = speedMult === 1 ? 2.5 : 1;
    speedBtn.textContent = speedMult === 1 ? '1x' : '2.5x';
  });

  copyBtn?.addEventListener('click', () => {
    const text = SCENES[currentScene]?.copy || '';
    if (copyText) copyText(text, copyBtn);
  });

  window.addEventListener('groundhog:select-scene', (e) => {
    if (e.detail?.scene) selectScene(e.detail.scene);
  });

  runScene(currentScene);
}
