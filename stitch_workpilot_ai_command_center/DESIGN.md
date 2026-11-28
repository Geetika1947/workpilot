---
name: WorkPilot
colors:
  surface: '#f7f9ff'
  surface-dim: '#d7dae0'
  surface-bright: '#f7f9ff'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f1f4fa'
  surface-container: '#ebeef4'
  surface-container-high: '#e5e8ee'
  surface-container-highest: '#dfe3e8'
  on-surface: '#181c20'
  on-surface-variant: '#414754'
  inverse-surface: '#2d3135'
  inverse-on-surface: '#eef1f7'
  outline: '#727785'
  outline-variant: '#c1c6d6'
  surface-tint: '#005bc0'
  primary: '#005bbf'
  on-primary: '#ffffff'
  primary-container: '#1a73e8'
  on-primary-container: '#ffffff'
  inverse-primary: '#adc7ff'
  secondary: '#006e2b'
  on-secondary: '#ffffff'
  secondary-container: '#93f59e'
  on-secondary-container: '#00722d'
  tertiary: '#b81d17'
  on-tertiary: '#ffffff'
  tertiary-container: '#dc392c'
  on-tertiary-container: '#ffffff'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#d8e2ff'
  primary-fixed-dim: '#adc7ff'
  on-primary-fixed: '#001a41'
  on-primary-fixed-variant: '#004493'
  secondary-fixed: '#96f8a1'
  secondary-fixed-dim: '#7adb87'
  on-secondary-fixed: '#002108'
  on-secondary-fixed-variant: '#00531f'
  tertiary-fixed: '#ffdad5'
  tertiary-fixed-dim: '#ffb4a9'
  on-tertiary-fixed: '#410001'
  on-tertiary-fixed-variant: '#930004'
  background: '#f7f9ff'
  on-background: '#181c20'
  surface-variant: '#dfe3e8'
typography:
  display-lg:
    fontFamily: Plus Jakarta Sans
    fontSize: 44px
    fontWeight: '600'
    lineHeight: 52px
    letterSpacing: -0.02em
  display-lg-mobile:
    fontFamily: Plus Jakarta Sans
    fontSize: 32px
    fontWeight: '600'
    lineHeight: 40px
    letterSpacing: -0.015em
  headline-xl:
    fontFamily: Plus Jakarta Sans
    fontSize: 28px
    fontWeight: '600'
    lineHeight: 36px
    letterSpacing: -0.015em
  headline-xl-mobile:
    fontFamily: Plus Jakarta Sans
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
    letterSpacing: -0.01em
  headline-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
    letterSpacing: -0.01em
  title-lg:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '600'
    lineHeight: 24px
    letterSpacing: -0.005em
  title-md:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '600'
    lineHeight: 20px
    letterSpacing: 0em
  body-lg:
    fontFamily: Inter
    fontSize: 15px
    fontWeight: '400'
    lineHeight: 24px
    letterSpacing: 0em
  body-md:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 20px
    letterSpacing: 0em
  body-sm:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 16px
    letterSpacing: 0.01em
  label-lg:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: '500'
    lineHeight: 18px
    letterSpacing: 0.01em
  label-md:
    fontFamily: Inter
    fontSize: 11px
    fontWeight: '500'
    lineHeight: 16px
    letterSpacing: 0.02em
  label-caps:
    fontFamily: Inter
    fontSize: 11px
    fontWeight: '600'
    lineHeight: 14px
    letterSpacing: 0.06em
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  gutter: 1.5rem
  gutter-sm: 1rem
  margin: 2rem
  margin-mobile: 1rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2rem
---

## Brand & Style

This design system establishes an ultra-refined, intentional enterprise productivity environment. Inspired by the functional precision and approachable clarity of modern Material engineering, the interface prioritizes cognitive ease, structured organization, and frictionless navigation across deep organizational workflows.

The design language balances **Modern Utilitarianism** with **Soft Workspace Ergonomics**:
- Crisp, clinical boundaries combined with friendly, human-centered type geometry.
- Pure utility without visual fatigue: high-contrast typography, clear hierarchy, and intentional whitespace replace heavy visual ornament.
- Immediate clarity and visual calmness, transforming high-density operations into an intuitive, lightweight command center.

## Colors

The palette revolves around clean, recognizable workspace utility tones set against layered, low-luminance neutral backgrounds:

- **Primary (`#1a73e8`)**: The functional focal point for dominant actions, active workspace states, selections, and high-priority interactive cues.
- **Secondary (`#188038`)**: Conveys operational success, health indices, completed workflow stages, and affirmative confirmation states.
- **Tertiary (`#ea4335`)**: Reserved for system alerts, critical path blockers, blocking dependencies, and immediate destructive warnings.
- **Neutral (`#5f6368`)**: The cornerstone tone for structural typography, secondary icons, inactive interactive tabs, and utility iconography.

### Background & Surface Hierarchy
- **Canvas Base**: Pure white (`#ffffff`) for dominant workspace surfaces, cards, and active document sheets.
- **App Canvas Substrate**: Subtle off-white (`#f8f9fa`) behind main panels and dense dashboard grids.
- **Muted Surface Fill**: Soft stone (`#f1f3f4`) for hovered list rows, inactive chips, toolbar groupings, and input background rest states.
- **Structural Dividing Line**: Thin, clinical slate border (`#dadce0`) establishing precise separation without visual weight.

## Typography

The typography couples geometric warmth with high-legibility tabular engineering. 

- **Display & Headlines (`Plus Jakarta Sans`)**: Delivers geometric structure and open counters reminiscent of approachable enterprise software design. Use semi-bold weights (`600`) to anchor views, section heads, and summary totals without overwhelming the screen.
- **Body & Controls (`Inter`)**: Drives micro-copy, body text, form elements, and dense data tables. Inter's tall x-height, distinct letterforms, and structural neutrality ensure maximum legibility across sustained dashboard reading.
- **Micro Labels (`Inter` with upper tracking)**: Category kickers, table column sorting tokens, and pill meta-tags utilize `label-caps` for fast scannability in high-density data visualizations.

## Layout & Spacing

The layout is constructed on an adaptable 12-column fluid grid system anchored by an 8pt modular spacing rhythm.

### Grid & Breakpoints
- **Desktop (>= 1200px)**: 12-column responsive layout, 24px (`1.5rem`) gutters, 32px (`2rem`) outer margins. Supports a fixed 256px collapsible left navigation rail paired with a flexible command canvas.
- **Tablet (768px - 1199px)**: 8-column layout, 16px (`1rem`) gutters, 24px (`1.5rem`) outer canvas margins. Left navigation collapses into a consolidated icon-rail (72px) or full overlay drawer.
- **Mobile (< 768px)**: 4-column layout, 16px (`1rem`) gutters, 16px (`1rem`) outer margins. Navigation pivots to a bottom application bar or full-screen overlay sheet.

### Spacing Philosophy
Whitespace is structural, not decorative. Use `space-xs` and `space-sm` for strictly related internal controls (e.g., icons nestled in input containers or tag pills). Use `space-md` for standard card padding and panel partitions. Employ `space-lg` and `space-xl` solely to delineate independent functional modules and major dashboard sections.

## Elevation & Depth

This design system avoids dark or heavy drop shadows, relying instead on clean surface transitions, crisp borders, and ultra-diffused atmospheric lift.

- **Level 0 (Flat / Inset)**: Background surface `#f8f9fa` with direct inline dividers (`1px solid #dadce0`). Used for table bands, structural toolbars, and inactive canvas panels.
- **Level 1 (Card & Module Resting)**: Elevated via crisp border encapsulation (`1px solid #dadce0`) against `#ffffff` with a subtle ground shadow: `0 1px 2px 0 rgba(60, 64, 67, 0.08)`.
- **Level 2 (Interactive Hover & Context Panels)**: On hover or active focus, cards transition to: `0 1px 3px 1px rgba(60, 64, 67, 0.15), 0 1px 2px 0 rgba(60, 64, 67, 0.08)`.
- **Level 3 (Flyouts, Menus & Dropdowns)**: Floating contextual menus, user pickers, and tooltips cast an ambient elevated shadow: `0 4px 12px 0 rgba(60, 64, 67, 0.16)`.
- **Level 4 (Modal Sheets & Command Center Overlays)**: Centered command palettes (`Cmd+K`) and urgent confirmation dialogues: `0 8px 24px -4px rgba(60, 64, 67, 0.24)`.

## Shapes

The interface balances crisp container geometry with tactile, approachable curves:

- **Pill Geometry (`9999px`)**: Fully circular radii are reserved for primary action buttons, status badges, contextual filter chips, and user presence avatars. This imparts the signature friendly productivity feel.
- **Container Geometry (`8px` / `0.5rem`)**: Standard dashboard cards, data tables, inline input wrappers, and panel dividers use a controlled 8px radius to preserve visual structure and spatial efficiency.
- **Overlay Panels (`12px` - `16px`)**: Floating command prompts, contextual toolbars, and modal windows use slightly larger radii (`rounded-lg` / `rounded-xl`) to clearly differentiate elevated interface elements from the base canvas.

## Components

### Buttons
- **Primary**: Solid `#1a73e8` background with crisp white typography, fully rounded pill radius (`9999px`), 36px height for standard actions, 44px for primary dashboard CTAs. Hover state deepens to `#1765cc` with subtle ambient lift.
- **Secondary / Outlined**: Transparent background, `1px solid #dadce0` border, `#1a73e8` text, pill radius. On hover, background shifts to a soft blue wash (`#f4f8fe`).
- **Tonal / Ghost**: `#f1f3f4` background with `#3c4043` text for utilitarian commands. Hover transitions to `#e8eaed`.

### Badges & Filter Chips
- **Status Badges**: Pill-shaped (`rounded-full`), 24px height, horizontal padding of `8px`. Tinted translucent backgrounds paired with deep high-contrast text:
  - *Active / Success*: Background `#e6f4ea`, Text `#137333`.
  - *Pending / Warning*: Background `#fef7e0`, Text `#b06000`.
  - *Critical / High*: Background `#fce8e6`, Text `#c5221f`.
  - *Neutral / Inactive*: Background `#f1f3f4`, Text `#5f6368`.
- **Interactive Chips**: 32px height, pill radius, `1px solid #dadce0` border, white background. Selected state applies `#e8f0fe` surface fill, `#1a73e8` border, and `#1967d2` typography with a small close icon.

### Form Inputs & Search Fields
- **Global Command Search (Header)**: 48px height, rounded-full (`9999px`) or `rounded-lg` (`8px`), background `#f1f3f4`, subtle placeholder `#5f6368`. On focus: white background, `1px solid #1a73e8`, accompanied by an ambient Level 2 shadow.
- **Field Inputs**: 40px height, `rounded-md` (8px), `1px solid #dadce0` perimeter border, pure white background. Active focus removes outer glow in favor of a crisp `2px solid #1a73e8` ring.

### Checkboxes & Radio Controls
- **Checkboxes**: 18px x 18px, 4px corner radius, `2px solid #5f6368` border. Active state fills with `#1a73e8` featuring a clean white checkmark vector.
- **Radio Buttons**: 18px diameter circular boundary, `2px solid #5f6368`. Selected state renders `#1a73e8` ring with a 6px centered blue dot.

### Cards & Metrics Modules
- Pure white `#ffffff` surface, bounded by `1px solid #dadce0`, `rounded-md` (`8px`) corners. 
- Internal padding matches `space-lg` (`1.5rem`).
- Metric headers place the uppercase label kicker (`label-caps`) above a bold primary metric (`headline-xl`), with an adjacent pill badge reflecting trend delta.

### Lists & Data Tables
- Header row uses `#f8f9fa` substrate, `1px solid #dadce0` bottom border, with `label-caps` in `#5f6368`.
- Row height fixed at 48px (dense) or 56px (standard). Alternating rows remain white; hover state triggers a clean `#f8f9fa` transition across the entire row width.

### Command Center Palette (`Cmd+K`)
- Centered modal dialog, max width 640px, `rounded-xl` (`16px`), Level 4 elevation.
- Houses a borderless top search input with 20px typography, followed by a categorized list of quick actions, recent files, and workflow switches delineated by subtle divider lines (`#f1f3f4`).