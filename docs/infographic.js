// Groundhog Agency Infographic Starter Module — hydrates #agency-infographic-root.
// Interactive pipeline walkthrough ready for future animated SVG/canvas expansion.

const STAGES = [
  {
    step: '01',
    cmd: '/spec',
    label: 'Grill & Ticket',
    title: '01 · Clarify scope before writing a line',
    desc: 'Interviews the maintainer, captures a concise specification, and files ready-for-agent GitHub issues with explicit acceptance criteria and verify commands.',
    guardrail: 'Guardrail: tickets stay scoped to expected files with an executable verify contract.',
    snippet: '$ /spec "rebuild GitHub Pages shell"\n-> spec #53 created\n-> filed ready-for-agent tickets #55, #56, #57',
  },
  {
    step: '02',
    cmd: '/next-all',
    label: 'Parallel Worktrees',
    title: '02 · Dispatch isolated implementers',
    desc: 'Spawns up to 3 implementers in parallel isolated worktrees (gwt + sesh or Antigravity shared workspaces) on agent/<persona>/t-<N>-<slug> branches.',
    guardrail: 'Guardrail: direct pushes to main/master are blocked locally and by GitHub rulesets.',
    snippet: '$ gwt add agent/implementer/t-55-pages --sesh\n-> isolated worktree ready\n-> TDD loop starts on ticket #55',
  },
  {
    step: '03',
    cmd: 'agent-box',
    label: 'Offline Verify',
    title: '03 · Zero-network, zero-credential TDD',
    desc: 'Runs unit tests and linters inside Groundhog’s hardened offline container with --network=none, --read-only, --cap-drop=ALL, .git:ro, and 185+ pytest + 246+ shell checks.',
    guardrail: 'Guardrail: sensitive host dirs (~/.ssh, ~/.aws, ~/.config/groundhog) cannot be mounted.',
    snippet: '$ agent-box -- make verify\n--user 1000:1000 --network=none --read-only\n185+ pytest · 246+ shell checks · 0 leaks',
  },
  {
    step: '04',
    cmd: 'agency-gtq',
    label: 'Fresh Reviewer',
    title: '04 · Independent fresh-context review',
    desc: 'A separate read-only reviewer audits the diff and rendered screenshots against every acceptance criterion, recording a structured verdict via agency-gtq.',
    guardrail: 'Guardrail: no self-approval; every pass/fail verdict is logged to local metrics.',
    snippet: '$ agency-gtq verdict --ticket 55 --pass\n-> reviewer verdict recorded\n-> ready for scoped PR creation',
  },
  {
    step: '05',
    cmd: 'agent-gh',
    label: 'Scoped Broker',
    title: '05 · 1-hour single-repo GitHub App broker',
    desc: 'Commits with a dedicated signing-only key and mints a 1-hour single-repo token via agent-git / agent-gh. Autonomous repos squash-merge when checks pass; human-review repos pause with needs-human-review.',
    guardrail: 'Guardrail: human Secretive Secure Enclave keys are never exposed to agents.',
    snippet: '$ agent-gh pr create --label agent-authored\n-> signed commit verified\n-> policy: autonomous -> squash-merge on green',
  },
  {
    step: '06',
    cmd: '/retro',
    label: 'BM25 Knowledge',
    title: '06 · Persist learnings across projects',
    desc: 'Logs reusable patterns, library quirks, and pitfalls into ~/.agency-kb (synced via custom/agency-kb/) so future agents retrieve them with agency-kb search.',
    guardrail: 'Guardrail: works identically across Claude Code, Antigravity, and Codex.',
    snippet: '$ agency-kb search "pqc ssh"\n[pattern] Load 050-hardening.conf before 100-macos.conf',
  },
];

export function mountInfographic(root, { prefersReducedMotion = false } = {}) {
  if (!root) return;

  let activeIndex = 0;
  let autoTimer = null;

  const stagesHtml = STAGES.map(
    (s, i) => `
      <button class="agency-stage${i === 0 ? ' active' : ''}" type="button" role="tab" aria-selected="${i === 0}" data-index="${i}">
        <span class="stage-step">${s.step}</span>
        <span class="stage-cmd">${s.cmd}</span>
        <span class="stage-label">${s.label}</span>
      </button>
    `,
  ).join('');

  root.innerHTML = `
    <div class="agency-shell">
      <div class="agency-stages" role="tablist" aria-label="Groundhog Agency workflow stages">${stagesHtml}</div>
      <div class="agency-detail" data-role="detail" aria-live="polite"></div>
      <div class="agency-controls">
        <div class="agency-btn-group">
          <button class="demo-ctrl" type="button" data-action="prev">← Prev</button>
          <button class="demo-ctrl" type="button" data-action="next">Next →</button>
          <button class="demo-ctrl" type="button" data-action="autoplay">${prefersReducedMotion ? 'Auto-step: Off' : 'Auto-step: Off'}</button>
        </div>
        <div class="agency-btn-group">
          <a href="#demo" class="btn btn-secondary" data-action="watch-agency">Watch in Terminal ↑</a>
          <a href="https://github.com/gofastercloud/groundhog/blob/main/skills/groundhog/SKILL.md" class="btn btn-ghost" target="_blank" rel="noopener">Read SKILL.md ↗</a>
        </div>
      </div>
      <div class="agency-specs">
        <div class="agency-spec-cell">
          <h3>3 Canonical Skill Paths</h3>
          <p>Ansible links skills cleanly into <code>~/.claude/skills</code>, <code>~/.gemini/config/skills</code>, and <code>~/.agents/skills</code> while pruning retired duplicate paths.</p>
        </div>
        <div class="agency-spec-cell">
          <h3>5 Agency Wrappers + Fallback</h3>
          <p><code>agency_enabled</code> installs <code>agency-install</code>, <code>agency-dash</code>, <code>agency-gtq</code>, <code>agency-report</code>, and <code>agency-kb</code> globally, with portable <code>.agents/ops.py</code> fallback in every repo.</p>
        </div>
        <div class="agency-spec-cell">
          <h3>Strict Local &amp; VM Gates</h3>
          <p><code>make verify</code> enforces 185+ pytest cases &amp; 246+ shell checks, Gitleaks, ShellCheck, Ruff, ty, and <code>ansible-lint</code>; <code>make vm-test</code> proves fresh-Mac repeatability.</p>
        </div>
      </div>
    </div>
  `;

  const detailEl = root.querySelector('[data-role="detail"]');
  const stageBtns = Array.from(root.querySelectorAll('.agency-stage'));
  const prevBtn = root.querySelector('[data-action="prev"]');
  const nextBtn = root.querySelector('[data-action="next"]');
  const autoBtn = root.querySelector('[data-action="autoplay"]');
  const watchBtn = root.querySelector('[data-action="watch-agency"]');

  function renderStage(index) {
    activeIndex = (index + STAGES.length) % STAGES.length;
    const stage = STAGES[activeIndex];

    stageBtns.forEach((btn, i) => {
      const isCurrent = i === activeIndex;
      btn.classList.toggle('active', isCurrent);
      btn.setAttribute('aria-selected', String(isCurrent));
    });

    if (detailEl) {
      detailEl.innerHTML = `
        <div class="agency-detail-copy">
          <h3>${stage.title}</h3>
          <p>${stage.desc}</p>
          <p class="agency-guardrail">${stage.guardrail}</p>
        </div>
        <pre class="agency-detail-cmd">${stage.snippet}</pre>
      `;
    }
  }

  function stopAuto() {
    if (autoTimer) {
      clearInterval(autoTimer);
      autoTimer = null;
    }
    if (autoBtn) autoBtn.textContent = 'Auto-step: Off';
  }

  stageBtns.forEach((btn) => {
    btn.addEventListener('click', () => {
      stopAuto();
      renderStage(Number(btn.dataset.index));
    });
  });

  prevBtn?.addEventListener('click', () => {
    stopAuto();
    renderStage(activeIndex - 1);
  });

  nextBtn?.addEventListener('click', () => {
    stopAuto();
    renderStage(activeIndex + 1);
  });

  autoBtn?.addEventListener('click', () => {
    if (autoTimer) {
      stopAuto();
      return;
    }
    autoBtn.textContent = 'Auto-step: On';
    autoTimer = setInterval(() => renderStage(activeIndex + 1), 3200);
  });

  watchBtn?.addEventListener('click', () => {
    window.dispatchEvent(new CustomEvent('groundhog:select-scene', { detail: { scene: 'agency' } }));
  });

  renderStage(0);
}
