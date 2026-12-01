---
version: alpha
name: ORBIT Obsidian Intelligence
description: A dark, evidence-focused project intelligence system for enterprise software delivery.
colors:
  primary: "#C7C1AF"
  on-primary: "#101613"
  secondary: "#65D8CC"
  on-secondary: "#061514"
  background: "#020404"
  on-background: "#F4F6F5"
  surface: "#0D1415"
  on-surface: "#F4F6F5"
  surface-raised: "#142022"
  sidebar: "#080D0E"
  border: "#293738"
  selected: "#252723"
  text-secondary: "#B0BBBB"
  success: "#65CFA4"
  warning: "#D9AD62"
  error: "#F18B8B"
  violet: "#B7A3D4"
  light:
    background: "#EDF3F1"
    surface: "#F9FCFB"
    surface-raised: "#E6EFEC"
    sidebar: "#F6FAF8"
    border: "#C6D6D2"
    on-surface: "#172522"
    text-secondary: "#435653"
    primary: "#755933"
    secondary: "#126B63"
    success: "#32694D"
    warning: "#79521F"
    error: "#973C3C"
typography:
  headline-lg:
    fontFamily: Manrope
    fontSize: 36px
    fontWeight: 760
    lineHeight: 1.18
    letterSpacing: "-0.025em"
  headline-md:
    fontFamily: Manrope
    fontSize: 18px
    fontWeight: 720
    lineHeight: 1.25
  body-md:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: 400
    lineHeight: 1.55
  label-md:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: 600
    lineHeight: 1.35
  code-md:
    fontFamily: JetBrains Mono
    fontSize: 13px
    fontWeight: 400
    lineHeight: 1.6
rounded:
  sm: 6px
  md: 10px
  lg: 14px
  full: 9999px
spacing:
  xs: 4px
  sm: 8px
  md: 16px
  lg: 24px
  xl: 32px
  desktop:
    sidebar: 215px
    header: 62px
    gutter: 16px
  mobile:
    gutter: 12px
    target: 44px
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    typography: "{typography.label-md}"
    rounded: "{rounded.sm}"
    padding: 10px
  panel:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface}"
    rounded: "{rounded.md}"
    padding: 16px
  navigation-active:
    backgroundColor: "{colors.selected}"
    textColor: "{colors.primary}"
    rounded: "{rounded.sm}"
    padding: 8px
  copilot-launcher:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.on-secondary}"
    typography: "{typography.label-md}"
    rounded: "{rounded.md}"
    padding: 10px
  navigation-rail:
    backgroundColor: "{colors.sidebar}"
    textColor: "{colors.text-secondary}"
  input:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.on-surface}"
    rounded: "{rounded.sm}"
  divider:
    backgroundColor: "{colors.border}"
    height: 1px
  badge-success:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.success}"
  badge-warning:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.warning}"
  badge-error:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.error}"
  graph-category:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.violet}"
  light-canvas:
    backgroundColor: "{colors.light.background}"
    textColor: "{colors.light.on-surface}"
  light-panel:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.on-surface}"
  light-navigation-rail:
    backgroundColor: "{colors.light.sidebar}"
    textColor: "{colors.light.text-secondary}"
  light-divider:
    backgroundColor: "{colors.light.border}"
    height: 1px
  light-navigation-active:
    backgroundColor: "{colors.light.surface-raised}"
    textColor: "{colors.light.primary}"
  light-action-link:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.secondary}"
  light-badge-success:
    backgroundColor: "{colors.light.surface-raised}"
    textColor: "{colors.light.success}"
  light-badge-warning:
    backgroundColor: "{colors.light.surface-raised}"
    textColor: "{colors.light.warning}"
  light-badge-error:
    backgroundColor: "{colors.light.surface-raised}"
    textColor: "{colors.light.error}"
---

## Overview

ORBIT is an enterprise workspace for taking a project from intake to governed delivery. The surface treatment is matte, quiet and technical. The orbital brand mark and project graph express the product identity. The shared frame supports quick movement between related evidence and actions.

## Colors

Use the darkest canvas behind panels and a slightly raised surface for controls and nested inspectors. Champagne identifies the orbital brand, selected navigation and occasional primary emphasis. Teal identifies links, focus and active intelligence. Reserve green for positive outcomes, amber for warnings and rose for errors. Pair each status color with a text label. The light palette uses lower-chroma neutrals and deeper accents for the same roles.

## Typography

Use Manrope for page titles and headings, Inter for interface text and JetBrains Mono for code, trace IDs and log output. Keep navigation, table metadata and action labels compact and legible. Use tabular numbers in elapsed times, counts and capacity figures.

## Layout

Use a compact desktop command bar with a left navigation rail, a flexible main workspace and a contextual inspector when it helps with the task. Collapse navigation on smaller viewports. Stack inspectors after their primary content and give wider tables scroll containment. Keep essential actions reachable at 390px.

## Elevation & Depth

Create depth with tonal surfaces, fine borders and restrained shadows. Use a faint orbital image in the Executive Dashboard banner and subtle teal shading around the intelligence graph. Reserve heavier elevation for focused overlays.

## Shapes

Use 6px radii for controls, 10px for panels and 14px for larger floating surfaces. Use pills for short statuses. Use circles for graph nodes and the orbital mark.

## Motion & Micro-interaction

Use roughly 120ms for hover and focus feedback and 180ms for panels entering. Respect reduced-motion preferences. Indicate pending work with readable status and accessible announcements.

## Voice & Content Strategy

Name actions by their outcome. Label data with its project, version or revision when scope matters. Use Unavailable when a value was omitted by the source and zero when zero was measured. Show the reason for unavailable actions and the next valid workflow step.

## Components

Use a shared project switcher, command search, breadcrumb, stage navigation, action bar, status badges, evidence table, contextual inspector, confirmation dialog and Copilot launcher. Use accessible fallback lists for graph navigation and persistent labels for editable forms.

## Do's and Don'ts

- Use one clear primary action for each work area.
- Keep version context and approval controls near the artifact they govern.
- Let users inspect evidence, provenance and recoverable errors.
- Avoid decorative cards that duplicate surrounding information.
- Avoid fake generation percentages, placeholder health scores and implied approval.

