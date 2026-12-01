---
name: Obsidian Cybernetic Tactical HUD
colors:
  surface: '#0c1420'
  surface-dim: '#0c1420'
  surface-bright: '#323947'
  surface-container-lowest: '#070e1a'
  surface-container-low: '#141c28'
  surface-container: '#18202c'
  surface-container-high: '#232a37'
  surface-container-highest: '#2d3542'
  on-surface: '#dbe3f4'
  on-surface-variant: '#bac9cc'
  inverse-surface: '#dbe3f4'
  inverse-on-surface: '#29313e'
  outline: '#849396'
  outline-variant: '#3b494c'
  surface-tint: '#00daf3'
  primary: '#c3f5ff'
  on-primary: '#00363d'
  primary-container: '#00e5ff'
  on-primary-container: '#00626e'
  inverse-primary: '#006875'
  secondary: '#66d9cd'
  on-secondary: '#003733'
  secondary-container: '#1da197'
  on-secondary-container: '#00302c'
  tertiary: '#ffeacc'
  on-tertiary: '#422c00'
  tertiary-container: '#ffc863'
  on-tertiary-container: '#765300'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#9cf0ff'
  primary-fixed-dim: '#00daf3'
  on-primary-fixed: '#001f24'
  on-primary-fixed-variant: '#004f58'
  secondary-fixed: '#84f5e9'
  secondary-fixed-dim: '#66d9cd'
  on-secondary-fixed: '#00201d'
  on-secondary-fixed-variant: '#00504a'
  tertiary-fixed: '#ffdea9'
  tertiary-fixed-dim: '#ffba27'
  on-tertiary-fixed: '#271900'
  on-tertiary-fixed-variant: '#5e4100'
  background: '#0c1420'
  on-background: '#dbe3f4'
  surface-variant: '#2d3542'
typography:
  display-lg:
    fontFamily: Manrope
    fontSize: 48px
    fontWeight: '800'
    lineHeight: 56px
    letterSpacing: -0.02em
  display-lg-mobile:
    fontFamily: Manrope
    fontSize: 32px
    fontWeight: '800'
    lineHeight: 40px
    letterSpacing: -0.01em
  headline-lg:
    fontFamily: Manrope
    fontSize: 32px
    fontWeight: '700'
    lineHeight: 40px
    letterSpacing: -0.01em
  headline-lg-mobile:
    fontFamily: Manrope
    fontSize: 24px
    fontWeight: '700'
    lineHeight: 32px
  headline-md:
    fontFamily: Manrope
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
  headline-sm:
    fontFamily: Manrope
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
  title-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '600'
    lineHeight: 24px
  body-lg:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 24px
  body-md:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 20px
  body-sm:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 16px
  label-lg:
    fontFamily: JetBrains Mono
    fontSize: 14px
    fontWeight: '500'
    lineHeight: 20px
    letterSpacing: 0.04em
  label-md:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 16px
    letterSpacing: 0.06em
  label-sm:
    fontFamily: JetBrains Mono
    fontSize: 10px
    fontWeight: '500'
    lineHeight: 14px
    letterSpacing: 0.08em
rounded:
  sm: 0.125rem
  DEFAULT: 0.25rem
  md: 0.375rem
  lg: 0.5rem
  xl: 0.75rem
  full: 9999px
spacing:
  gutter: 1rem
  gutter-lg: 1.5rem
  margin: 1.25rem
  margin-lg: 2.5rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2.5rem
---

## Brand & Style

This design system expresses a high-velocity tactical HUD aesthetic engineered for mission-critical enterprise environments. It synthesizes Stark-grade computational cockpits with high-density aerospace telemetrics. The UI evokes clinical control, hyper-precision, and situational omniscience.

### Visual Style
- **Aesthetic Direction**: Tactical Cybernetic HUD meets Stark Glassmorphism.
- **Surface Architecture**: Deep midnight obsidian canvases punctuated by frosted holographic glass panels (`backdrop-filter: blur(16px)`), micro-segmented data grids, and hairline reticle brackets (`1px` width).
- **HUD Language**: Corner notches, structural crosshairs, optical glows, active scanlines, and telemetry badges. Data is treated as physical light emitted through obsidian plates.

## Colors

The color architecture is built strictly on an emissive dark mode model, operating on photon-radiance contrast rather than ambient surface bounce.

### Functional Roles
- **Canvas Base (`#04080F`)**: Infinite vacuum background; eliminates eye strain during sustained tactical operations.
- **Surface Layer 1 (`#08101C`)**: Structural obsidian substrate for cards, drawers, and persistent rails.
- **Surface Layer 2 (`#0D1B2A` at 60% opacity)**: Frosted telemetry layers with hairline borders.
- **Primary Accent (`#00E5FF` - Stark Electric Cyan)**: Primary action states, targeting brackets, active node vectors, and focus coronas.
- **Secondary Accent (`#65D8CC` - Holographic Teal)**: Secondary readouts, telemetry confirmations, nominal status meters, and secondary data series.
- **Tertiary Alert (`#FFB703` - Repulsor Gold)**: Warning states, load threshold alarms, override switches, and critical telemetry anomalies.
- **Subdued Wireframes (`#00E5FF18` - Cyan Alpha)**: Micro-gridlines, reticles, and optical framing elements.

## Typography

The typographic hierarchy balances structural authority with instrument telemetry:
- **Display & Headings (Manrope)**: High-density sans-serif with geometric precision. Use for system module titles, high-level dashboards, and primary modal headers.
- **Interface & Narrative (Inter)**: Neutral readability for enterprise workflows, forms, system logs, and dense analytical table cells.
- **Telemetry & Labels (JetBrains Mono)**: Monospaced precision for technical metadata, coordinates, system timestamps, latency figures, and status chips. Always set with uppercase tracking on `label-sm` and `label-md`.

## Layout & Spacing

The structural layout uses a responsive 12-column tactical grid with fluid density scaling.

### Canvas Grid Model
- **Micro-Gridlines**: The background features subtle CSS grid lines spaced at `32px` intervals with `rgba(0, 229, 255, 0.03)` opacity to reinforce HUD telemetry.
- **Breakpoints**:
  - `Mobile (< 768px)`: 4-column layout, `gutter: 1rem`, `margin: 1.25rem`. Complex telemetry cards reflow into collapsible HUD trays.
  - `Tablet (768px - 1199px)`: 8-column layout, `gutter: 1rem`, `margin: 1.5rem`.
  - `Desktop (≥ 1200px)`: 12-column fixed/fluid hybrid, max-width `1600px`, `gutter: 1.5rem`, `margin: 2.5rem`.
- **Rhythm**: Density is calibrated for operational efficiency. Tight spacing (`space-xs`, `space-sm`) separates inline telemetry tokens, while larger structural spacing (`space-lg`, `space-xl`) isolates functional radar/control consoles.

## Elevation & Depth

This system avoids traditional diffuse drop shadows. Depth is achieved via **luminous layering**, **optical glass refraction**, and **hairline edge illumination**.

### Depth Layers
1. **Tier 0 (Obsidian Foundation)**: Flat `#04080F` canvas.
2. **Tier 1 (Structural Console)**: `#08101C` with a `1px` border of `rgba(0, 229, 255, 0.12)`.
3. **Tier 2 (Floating Glass Panel)**: `rgba(13, 27, 42, 0.65)` with `backdrop-filter: blur(16px)` and an inner top highlight `inset 0 1px 0 0 rgba(0, 229, 255, 0.25)`.
4. **Tier 3 (Target / Focused Element)**: Outer cyan photonic aura: `0 0 16px rgba(0, 229, 255, 0.35)`, coupled with crisp `1px solid #00E5FF`.
5. **Tier 4 (Critical Alert HUD Modal)**: Outer gold photonic aura: `0 0 24px rgba(255, 183, 3, 0.4)`, layered over tinted dark obsidian `rgba(16, 12, 4, 0.85)` with blur.

## Shapes

The shape system employs disciplined, near-rectilinear contours to maintain military and aerospace precision.

- **Base Radius**: `0.25rem` (`roundedness: 1`). Soft enough to prevent harshness, sharp enough to convey high-spec hardware.
- **HUD Reticle Accents**: High-priority cards and panels use CSS clipped corners (`polygon` chamfers) or top-right/bottom-left corner brackets (`2px` tick marks in `#00E5FF`).
- **Pill Exceptions**: Confined solely to live HUD status indicators and system mode badges (`status-pill`), keeping them visually distinct from operational buttons and data fields.

## Components

### Buttons & HUD Trigger Controls
- **Primary Cybernetic Action**: Background `#00E5FF`, text `#04080F`, font `Manrope` 700. Glow aura on hover (`box-shadow: 0 0 18px rgba(0, 229, 255, 0.5)`). Corner chamfer accents.
- **Secondary HUD Action**: Glass background `rgba(0, 229, 255, 0.05)`, border `1px solid rgba(0, 229, 255, 0.35)`, text `#00E5FF`. Hover transitions to solid fill with `0 0 12px rgba(0, 229, 255, 0.3)`.
- **Alert Override**: Repulsor Gold `#FFB703` outline with pulsing glow `0 0 14px rgba(255, 183, 3, 0.4)`.

### Chips & Telemetry Tags
- **Structure**: Mono font (`JetBrains Mono`), uppercase, `label-sm`.
- **Nominal/Active**: Background `rgba(101, 216, 204, 0.1)`, border `1px solid #65D8CC`, text `#65D8CC`. Accompanied by a pulsing 6px radial dot.
- **Warning/Threshold**: Background `rgba(255, 183, 3, 0.1)`, border `1px solid #FFB703`, text `#FFB703`.

### Data Tables & Lists
- **Structure**: Obsidian panel containers with hairline horizontal dividers (`rgba(0, 229, 255, 0.08)`).
- **Header Row**: Monospaced column labels in `label-sm`, uppercase, color `#65D8CC` with trailing telemetry indices (`[CH-01]`, `[METRIC]`).
- **Row Interaction**: Hover triggers full-width scanline sweep (`linear-gradient(90deg, rgba(0,229,255,0.08) 0%, transparent 100%)`).

### Checkboxes & Toggle Switches
- **Checkboxes**: Square `16px` frames with `1px solid rgba(0, 229, 255, 0.4)`. Active state features a solid cyan center pip and subtle photon glow.
- **Switches**: Precision track with `1px` border, obsidian carriage, and a glowing cyan or teal reticle slug that slides smoothly with ease-out timing.

### Input Fields & Terminal Consoles
- **Field Canvas**: Subdued obsidian `#08101C` with `1px solid rgba(0, 229, 255, 0.2)`.
- **Focus Mode**: Border shifts to `#00E5FF` with a glowing inset baseline indicator and label transition to Stark Cyan.
- **Prefix / Suffix**: Tactical identifiers set in `JetBrains Mono` (`SYS//`, `LOC://`, `LAT/LONG`).

### Cards & HUD Containers
- **Construction**: Multi-layered glassmorphic modules. Hairline borders with accented L-shaped reticle marks on the opposing diagonal corners. Optional scan-bar decorative header displaying component uptime and ping.