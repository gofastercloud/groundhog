# Brand Profile: Groundhog (`groundhog.davebarton.cc`)

## Identity & Positioning

- **Domain / Repo:** `groundhog.davebarton.cc` (`gofastercloud/groundhog`)
- **Role & audience:** Security-minded macOS engineers and agentic builders who want a fresh or wiped Mac rebuilt into their exact hardened workstation in fifteen minutes, with zero private keys on disk and personal settings isolated in a separate private Git overlay.
- **Sibling relationship:** Complements `bordersquirrel.io` (*The Titanium Vault*: heavy basalt and machined copper autonomous factory) and `davebarton.cc` (*Tactile Studio Wall*: warm archival linen and editorial field notes). Groundhog shares their physical craft and refusal of generic SaaS templates while owning its own kinetic mechanical aesthetic.
- **Visual metaphor:** **The 06:00 Chrono-Burrow** — a Dieter Rams and Teenage Engineering split-flap alarm chronometer fused with a Swiss geological strata cutaway and CNC-milled Apple Silicon hardware modules.

## Design Rationale

- **Point of view:** Every fresh Mac begins at `06:00`. Rather than decorating a standard developer landing page, the interface acts as a tactile temporal instrument that scrubs from unboxed aluminium (`06:00`) to an identical hardened desk (`06:15`) while peeling open the subterranean strata underneath.
- **Focal hierarchy:** The mechanical `06:00 -> 06:15` split-flap chronometer and perspective-tilting macro hardware viewfinder claim the eye first; the interactive time-loop scrubber and bootstrap terminal claim it second; quiet tabular ledger lines carry verification metrics without neon badges.
- **Spatial rhythm:** Four distinct spatial instruments replace repetitive card rows: a broadcast cinema and live Ghostty terminal stage, a 3D isometric exploded strata stack, a rackmount hardware dip-switch console, and an asymmetric threat-simulation hardware dossier.
- **Interaction feel:** Crisp mechanical state flips (160ms split-flap digit turns, 3D strata plate separation, illuminated hardware rocker switches, threat-vector spotlight filtering, and a `NIGHT BURROW` / `06:00 DAYLIGHT` shutter toggle) backed by a scroll-coupled Three.js horological gyroscope.

## Colour Tokens

### Night Burrow (`:root` / `[data-theme="burrow"]`)

- **Canvas / background (`--surface-canvas` / `--bg`):** `#090B0E` (Deep Carbon Basalt — zero purple or navy tint)
- **Elevated panel (`--surface-panel` / `--surface`):** `#10141A` (Anodized Instrument Slate)
- **Recessed bezel (`--surface-raised` / `--surface-2`):** `#161C24` (Milled Aluminium Well)
- **Primary ink (`--ink-primary` / `--text`):** `#E8F0EC` (Crisp Phosphor-White Chalk)
- **Secondary ink (`--ink-secondary` / `--subtext1`):** `#B8C7C1` (Etched Alloy Legend)
- **Muted ink (`--ink-muted` / `--muted`):** `#7E8F89` (Machined Vernier Grey)
- **Rule / border (`--line-subtle` / `--border`):** `rgba(184, 199, 193, 0.16)`
- **Active rim (`--line-strong` / `--hairline-strong`):** `rgba(93, 242, 214, 0.48)`
- **Primary accent (`--accent-primary` / `--accent`):** `#5DF2D6` (Phosphor Time-Loop Mint)
- **Secondary accent (`--accent-signal` / `--peach`):** `#FF7847` (Split-Flap Signal Terracotta)
- **Verified status (`--accent-ok` / `--green`):** `#8CE99A` (Verification Sage)

### 06:00 Daylight Alloy (`[data-theme="daylight"]`)

- **Canvas / background (`--surface-canvas` / `--bg`):** `#ECEFEA` (Bead-Blasted Aluminium Chalk)
- **Elevated panel (`--surface-panel` / `--surface`):** `#F6F8F4` (Anodized Silver Plate)
- **Recessed bezel (`--surface-raised` / `--surface-2`):** `#E1E6DF` (Milled Instrument Tray)
- **Primary ink (`--ink-primary` / `--text`):** `#0E1318` (Deep Carbon Engraving)
- **Secondary ink (`--ink-secondary` / `--subtext1`):** `#2D3835` (Graphite Ink)
- **Muted ink (`--ink-muted` / `--muted`):** `#556460` (Etched Scale Grey)
- **Rule / border (`--line-subtle` / `--border`):** `rgba(14, 19, 24, 0.14)`
- **Primary accent (`--accent-primary` / `--accent`):** `#087F6B` (Deep Anodized Teal)
- **Secondary accent (`--accent-signal` / `--peach`):** `#C84718` (Anodized Signal Terracotta)
- **Verified status (`--accent-ok` / `--green`):** `#1B7F3B` (Engraved Pass Green)

## Typography

- **Display font:** `'Space Grotesk', -apple-system, BlinkMacSystemFont, sans-serif` (600–700, tight `-0.04em` tracking, crisp geometric numerals)
- **Body font:** `'Space Grotesk', -apple-system, BlinkMacSystemFont, sans-serif` (400–500, generous `1.65` line height, 15.5px–16px floor)
- **Monospace font (code, clock digits, telemetry):** `'JetBrains Mono', ui-monospace, SFMono-Regular, monospace` (`tabular-nums` enforced on all split-flap digits, step indices, and YAML lines)
- **Scale personality:** Monumental mechanical split-flap numerals and tight architectural display heads set against calm, unhurried body prose and razor-sharp monospaced hardware legends.

## Spatial & Interactive Feel

- **Grid & rhythm:** Asymmetric 12-column instrument frame (`1220px` max width) with exposed 1px Vernier coordinate hairlines, alternating wide visual stages with tactile split-pane inspectors.
- **Shape language:** Precision 4px–8px chamfered instrument corners, physical recessed switch wells, corner reticle ticks, and 1px hairline rules instead of soft drop shadows or frosted blur blobs.
- **Motion:** Tactile 160ms–260ms mechanical detents (split-flap card fold, isometric 3D Z-axis strata separation, scroll-coupled Three.js horological ring rotation). Honours `prefers-reduced-motion: reduce` across WebGL, CSS transitions, and terminal playback.

## Voice & Copy Rules

- **Locale:** Australian English (`colour`, `behaviour`, `customisations`, `defence`, `licence` as noun, `minimise`).
- **Sounds like:** Calm, direct, technically exact, dryly witty (`06:00` time-loop nod without camp).
- **Never sounds like:** AI-generated SaaS filler (`seamless`, `supercharge`, `unlock`, `delve`, `elevate`, `next-gen`, `robust`, `effortless`, or `"It's not just X; it's Y"`).
- **Implementation-detail discipline:** Hero headlines speak to the human result (waking up on a clean Mac with your exact hardened desk in 15 minutes); specific primitives (`mlkem768x25519-sha256`, `timestamp_type=global`, `/usr/local/lib/pam/`, 7-day release age) live in interactive inspectors, dossier specs, and terminal scenes.
