# Phase 3 theme specification (owner-supplied, 1 November 2026) and contrast check

**Status:** recorded for Phase 3. Nothing is implemented; Phase 3 starts only after approval. This specification replaces the palette given in the master plan (Chambray / Terracotta / Sandstone / Muslin / Clove). Every one of those colours is in this palette; Muslin is the same hex as Warm Ivory.

## Palette

| Token | Hex | Use |
|---|---|---|
| Dark Espresso | `#24160F` | Sidebar, landing background, dark navigation |
| Deep Chocolate | `#38251B` | Secondary dark surfaces, navigation hover, headings on light |
| Clove Brown | `#53443D` | Borders, secondary text on light, neutral or pending chart data |
| Bronze | `#A66A45` | Active navigation, buttons, selected tabs |
| Terracotta | `#AD7556` | Interactive elements, icons, primary chart series |
| Champagne Gold | `#D7AD70` | Logo, premium headings (on dark), highlights |
| Soft Gold | `#E9C895` | Hover, subtle accents, landing primary button |
| Sandstone | `#DCCFB8` | Secondary backgrounds, highlighted panels, card borders |
| Warm Ivory | `#F1EFE6` | Main application background |
| Cream White | `#FAF7F1` | Cards, forms, tables, chart background |
| Chambray Blue | `#7A9CB3` | Information cards, neutral analytics, secondary chart series |

**Surfaces:**
- **Landing:** Espresso background, gold headings, ivory body text, soft-gold primary button, bronze-outlined secondary button.
- **Dashboard:** ivory workspace, espresso sidebar, cream cards, bronze active navigation, chocolate headings, terracotta icons, Chambray information cards, sandstone borders.
- **Auth pages:** cream forms on espresso or ivory, bronze or terracotta buttons, chocolate headings; gold only in branding.
- **Charts:** terracotta (primary), Chambray (secondary), gold (supporting), clove (neutral or pending), on a cream background.

**Clinical status colours stay separate from decorative colours,** with clear labels and accessible indicators.

**Typography and style:**
- **Fonts:** serif for brand, headlines and selected section titles (Cormorant Garamond or Playfair Display); sans-serif for the interface (Inter or DM Sans).
- **Style:** subtle borders, balanced spacing, readable tables, restrained shadows. No heavy gradients, neon, glow, or decoration that gets in the way of veterinary data.
- **Hierarchy:** Espresso sidebar → Ivory workspace → Cream cards → Terracotta interactions → Gold highlights → Chambray analytics.
- **Coverage:** the theme applies to every module: landing, auth, dashboard, animals, lab, grading, transfers, pregnancy, analytics, reports, and the rest.

The owner's CSS variable block (`--background`, `--surface`, `--surface-secondary`, `--sidebar*`, `--primary`, `--primary-hover`, `--brand-gold*`, `--accent-*`, `--text-*`, `--border`, `--card`, `--input`) is the starting point for tokens.

## Contrast check (WCAG 2.x; formula checked on black/white = 21.00 and #777/white = 4.48)

Text needs 4.5:1 (3:1 at large or bold sizes); icons, chart marks and control borders need 3:1.

| Pairing | Ratio | Result |
|---|---|---|
| Gold on Espresso (landing headings) | 8.44 | Pass |
| Ivory on Espresso (landing body, sidebar text) | 15.23 | Pass |
| Espresso on Soft Gold (landing primary button) | 11.00 | Pass |
| Bronze border on Espresso | 3.99 | Pass (3:1) |
| Ivory on Chocolate (sidebar hover) | 12.58 | Pass |
| Chocolate on Ivory / Cream / Sandstone (headings, body) | 12.58 / 13.56 / 9.43 | Pass |
| Clove on Ivory / Cream / Sandstone (secondary text) | 8.06 / 8.68 / 6.04 | Pass |
| Terracotta icon on Cream / Ivory | 3.60 / 3.34 | Pass (3:1) |
| Clove chart series on Cream | 8.68 | Pass |
| Chocolate text on a Chambray card | 4.99 | Pass |
| Status danger / warning / info on Cream | 6.50 / 5.95 / 4.89 | Pass |
| **Clove muted text on Espresso (sidebar)** | **1.89** | **Fail** |
| **White on Bronze (buttons, active nav)** | **4.40** | **Fail** (passes only for large or bold text) |
| **Ivory on Bronze** | **3.82** | **Fail** |
| **White on Terracotta (hover)** | **3.85** | **Fail** |
| **Bronze text on Cream** | **4.12** | **Fail** |
| **Terracotta text on Cream** | **3.60** | **Fail** |
| **Gold on Cream** (text or chart) | **1.94** | **Fail** |
| **Soft Gold on Cream** | **1.49** | **Fail** |
| **Chambray chart mark on Cream** | **2.71** | **Fail** (3:1) |
| **White text on a Chambray card** | **2.90** | **Fail** |

### Nearest same-hue shades that pass (proposed, for approval)

| Use | Proposed | Ratio |
|---|---|---|
| Button and active-nav fill with white or ivory text | Bronze `#96603E` | 4.51 with ivory, ≥4.5 with white |
| Button hover with white text | Terracotta `#9F6A4D` | 4.52 |
| Bronze as link or text on cream | `#9D6441` | 4.53 |
| Muted text on the sidebar | Sandstone `#DCCFB8` (or `#967C70`) | 11.42 (4.52) |
| Chambray chart series on cream | `#6F94AD` | 3.01 (darker for margin) |
| Gold chart series on cream | `#BC8535`, or keep gold with a dark outline | 3.00 |
| Gold text | Only on Espresso or Chocolate | — |
| Text on Chambray | Chocolate, never white | 4.99 |

### Risks to design around

- **Status colours sit next to theme hues.**
  - Danger `#9d3730` is at 4°, Bronze at 23° and Terracotta at 21°.
  - Warning `#7a5a12` is at 42°, Gold at 36°.
  - Info `#35748a` is at 196°, Chambray at 204°.

  Every clinical status needs an icon and a text label, never colour alone. Brand-coloured fills should not be used for chips that sit beside status chips.
- **Charts need more than four series.** The dashboard gallery uses up to eight series and three verdict roles (above, below, no clear difference). The palette needs an extended, tested chart set from the same family, kept apart from status colours.
- **Rules this theme replaces.** Phase 3 must replace these documented rules (CLAUDE.md "Design system"), not mix with them:
  - the blue-grey "Sebum to Antibiotics" tokens and `#2E3645` text;
  - the pastel `CHART_SERIES` and `KPI_COLORS`;
  - `SilkBackdrop` (silk photo, glass bubbles, 74% white glass cards; the plan says no glassmorphism);
  - the landing page's black-text rule.
- **Reference image.** The owner's reference image has not been seen here. The hex values above are the owner's proposals.

## Owner decisions on policy (1 November 2026)

| Question | Decision |
|---|---|
| Q1 Self sign-up | **Approved by admin**: new accounts see nothing until an admin approves them |
| Q2 Organization creation | **Admin only** (no anonymous `/auth/register-organization`) |
| Q3 Export and analytics | **Not visible to viewers** |
| Q4 `admin` vs `organization_admin` | **The same** |
| Q5 Jenkins | **No action for now** |
