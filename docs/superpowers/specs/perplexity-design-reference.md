# Perplexity Discover — Design Reference (for the frontend)

Distilled from research. CONFIRMED items are observed from Perplexity's brand
assets / a high-fidelity clone; treat as the target look. Our screenshots show a
dark feed with serif headlines, a card grid, source-avatar stacks + "N sources",
category tabs (For You / Top / Topics dropdown), and a right rail.

## Color / dark theme (CONFIRMED hexes)
- Accent (single, saturated): **True Turquoise `#1FB8CD`** — used for citation
  chips, active tab underline, interactive highlights, links.
- Dark theme:
  - bg `#171615` (warm espresso-black)
  - surface/card `#23211f` (a half-step lighter than bg — subtle, not high contrast)
  - border `#4a433b` (low-contrast warm gray)
  - hover `#2b2825`
  - text `#f5f2ed`, muted text ~ `#a8a29a`
- Cards are only slightly lighter than the page; borders are faint. Avoid harsh contrast.

## Typography (CONFIRMED)
- **Serif display headlines** — use **Newsreader** (Google Fonts; editorial,
  optical sizing) or Source Serif 4 Display. Light/regular weight, large.
- **Sans body/UI** — **Inter** (or Geist), with system fallback.
- **Mono** — JetBrains Mono.
- Scale: headline 36–48px serif, section 20–24px, body 16–17px / line-height 1.6.
- Reading column ~720px max on the story page.

## Geometry & motion (CONFIRMED)
- Radii: primary cards `rounded-3xl` (~24px), secondary cards `rounded-2xl`
  (~16px), buttons/pills fully rounded.
- Soft, layered shadows (subtle).
- Motion: token-by-token streaming for chat answers; shimmer **skeleton loaders**
  for feed/answer; subtle hover background shift on cards; citation hover
  highlights the matching source card (shared `hoveredIndex`).

## Feed layout (CONFIRMED structure)
- Top: brand mark, tab row — **For You** / **Top** + **Topics dropdown**, Share.
- Main: responsive card grid. A **lead/featured card** spans wider, then a 2–3
  column grid. Use `grid-template-columns: repeat(auto-fill, minmax(320px,1fr))`
  with the hero spanning columns (match our screenshots: 1 big hero + a 3-up row +
  horizontal feature rows).
- **Card structure:** thumbnail image → category tag → **serif headline** →
  1–2 line summary → stacked source favicons + **"N sources"** → like/more.
- Right rail (v1): **interests widget** ("Make it yours" — select/save category
  interests). (We CUT Weather / Market / Trending for v1.)

## Story / article page (CONFIRMED structure)
- Hero image → serif headline → **source strip + "N sources"** → synthesized body
  with **inline turquoise citation chips `[n]`** and section headers → sources
  list/panel → **"Ask a follow-up…" chat composer** (our ChatPanel).
- Citation chip: small rounded turquoise superscript; **hover → preview card**
  (favicon + title + domain + snippet); **click → open source in new tab**.
- Sources strip: horizontal row of source cards (favicon + domain + title); show
  first ~4–6 then a **"+N sources"** pill opening a panel.
- Favicons derived client-side from domain (e.g. `https://www.google.com/s2/favicons?domain=<domain>&sz=64`).

## Citation UX rule (our quality edge)
Body markdown carries `[n]` tokens; ONE renderer parses them and joins each to
`citations[n-1]` to draw (1) inline chips, (2) the sources strip, (3) hover cards.
Validate every `[n]` resolves to a real source; drop dangling citations. (The
backend eval gate already enforces this — see spec §4E.)
