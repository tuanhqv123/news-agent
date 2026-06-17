# Discover — AI News Engine (Frontend)

A dark, editorial **Perplexity Discover-style** web app for an AI news engine.
Built with Next.js (App Router) + TypeScript, Tailwind, Radix/shadcn-style
primitives, lucide-react, and TanStack Query.

It renders a complete, polished UI **with zero backend** by falling back to
bundled demo data, and switches to the live FastAPI backend automatically when
it is reachable.

## Features

- **Discover feed** (`/`): sticky top nav (brand, For You / Top tabs, Topics
  dropdown, Share), an asymmetric editorial grid (1 wide hero + 3-up row +
  horizontal feature rows), category filter chips, and a "Make it yours"
  interests rail.
- **Story page** (`/p/[slug]`): hero image, serif headline + dek, source strip
  with a "+N sources" pill, synthesized body rendered from `body_markdown` with
  **inline turquoise citation chips `[n]`** (hover preview cards, click to open
  source), a Sources panel that highlights in sync with citation hovers, and a
  **ChatPanel** that streams answers from `POST /chat/{slug}` over SSE with an
  optional custom OpenAI-compatible model settings popover.
- **Resilient API client** (`lib/api.ts`): conforms to `CONTRACTS.md`, with a
  4s timeout and graceful fallback to `lib/mock.ts`. A subtle **"demo data"**
  badge appears when running on the fallback.

## Requirements

- Node.js 18.18+ (Node 20 recommended)
- npm

## Run locally

```bash
cd web
npm install
npm run dev          # http://localhost:3000
```

By default the client talks to `http://localhost:8000`. Override with:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

If the backend is not running, the app still renders fully from bundled demo
data (look for the "demo data" badge bottom-left).

## Build & start (production)

```bash
cd web
npm run build
npm run start        # serves the production build on :3000
```

## Docker

```bash
cd web
docker build \
  --build-arg NEXT_PUBLIC_API_URL=http://localhost:8000 \
  -t news-agent-web .

docker run -p 3000:3000 \
  -e NEXT_PUBLIC_API_URL=http://localhost:8000 \
  news-agent-web
```

> `NEXT_PUBLIC_API_URL` is inlined into the client bundle at **build time**, so
> set it via `--build-arg` for the value the browser will use.

## Environment

| Variable              | Default                 | Purpose                          |
|-----------------------|-------------------------|----------------------------------|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Base URL of the FastAPI backend. |

## How it maps to the backend (`CONTRACTS.md`)

| UI                | Endpoint                       |
|-------------------|--------------------------------|
| Feed              | `GET /feed?category=&tab=&page=`|
| Story             | `GET /posts/{slug}`            |
| Categories        | `GET /categories`              |
| Interests rail    | `POST /interests`              |
| Follow-up chat    | `POST /chat/{slug}` (SSE)      |

Types in `lib/types.ts` mirror the `FeedCard`, `PostDetail`, `Citation`,
`Source`, and `Category` shapes exactly.

## Project structure

```
app/
  layout.tsx            fonts (Newsreader/Inter/JetBrains Mono) + providers
  page.tsx              Discover feed (Suspense -> FeedView)
  p/[slug]/page.tsx     Story page (-> StoryLoader -> StoryView)
  story/[slug]/page.tsx alias that redirects to /p/[slug]
  globals.css           theme tokens, prose styles, skeleton shimmer
components/             TopNav, DiscoverFeed, StoryCard, CitedMarkdown,
                        CitationChip, SourcesList, ChatPanel, InterestPicker, …
  ui/                   button, badge, dropdown-menu, hover-card, popover, skeleton
lib/
  api.ts                typed client + mock fallback + SSE chat stream
  types.ts              CONTRACTS shapes
  mock.ts               bundled demo feed + one full PostDetail
  categories.ts         category key -> label -> lucide icon
  utils.ts              cn, favicon derivation, time formatting
```

## Citation rendering

`CitedMarkdown` parses `body_markdown` into blocks (headings, lists,
blockquotes, paragraphs) and tokenizes inline `[n]` markers. Each marker is
joined to `citations[marker===n]`; **dangling markers with no matching citation
are dropped**. Resolved markers render as turquoise chips (`CitationChip`) with a
hover preview (favicon + title + domain + supporting quote). A shared
`hoveredIndex` links each chip to its card in `SourcesList`, which highlights on
hover.
```
