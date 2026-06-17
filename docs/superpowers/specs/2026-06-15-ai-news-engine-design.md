# AI News Engine — Design Spec

**Date:** 2026-06-15
**Status:** Approved (decisions delegated to engineering)
**Reference product:** Perplexity Discover (study/clone target)

## 1. Summary

An automated, locally-runnable system that:

1. **Crawls** news from a curated set of sources (RSS feeds / sitemaps).
2. **Extracts** clean, structured content + media using **Defuddle**.
3. **Clusters** source documents that cover the *same real-world story* — **without an embedding model** (lexical similarity + an LLM confirmation pass).
4. **Synthesizes** ONE original, rewritten article per story from its N sources, with **inline paragraph/sentence-level citations** back to each source.
5. **Evaluates / guardrails** each article (faithfulness, citation accuracy, originality, safety) — a "harness" gate — traced in **Langfuse**. Failing articles stay `draft`.
6. **Categorizes** each article (Tech & Science, Business, Arts & Culture, Sports, Entertainment).
7. **Serves** the articles through a **Perplexity-Discover-style website**, including **chat with any article** over its sources.

The atomic unit is a **Story** (a real-world event) backed by N **Source Documents**, producing one cited **Post**.

## 2. Hard constraints / decisions

- **Runs entirely locally via Docker Compose.** No managed cloud services required.
- **No embedding model.** Clustering uses lexical signals (TF-IDF cosine + SimHash over title + lead paragraph) to form candidate groups, then an LLM confirmation pass to merge same-event docs. No vector DB / pgvector.
- **LLM access is OpenAI-compatible and configurable**, in two scopes:
  - **Pipeline scope** — operator-configured base URL + API key + model, used for crawl-time rewrite / categorize / cluster-confirm / eval.
  - **Chat scope** — end-user-configurable base URL + API key + model, used to chat with an article.
- **Media is re-hosted** to local S3-compatible storage (**MinIO**), not hot-linked.
- **Defuddle runs as a Node sidecar service** (it is a JS/TS library); the Python pipeline calls it over HTTP.
- **Pipeline language:** Python + LangGraph + Langfuse.
- **Frontend:** Next.js (App Router) + Tailwind + shadcn/ui (Radix) + Lucide + TanStack Query.
- v1 **cuts** the Perplexity finance/portal widgets (Weather, Market Outlook, Trending Companies).

## 3. Architecture

```
                 Orchestrator: Python + LangGraph + Langfuse
 Scheduler → Crawler → Extractor → Cluster → Synthesis → Eval/Guardrail → Publish
  (cron)    (RSS/      (Defuddle    (lexical   (rewrite +   (faithfulness,    (gate)
           sitemaps)    sidecar)     + LLM)     citations)   citation check,
                                                             safety) → Langfuse
                                            ↓
                          Postgres  +  MinIO (media)  ←  FastAPI  ←  Next.js web
                                                            ↑
                                                    Chat (RAG over sources)
```

### Services (docker-compose)

| Service     | Tech                         | Responsibility |
|-------------|------------------------------|----------------|
| `db`        | Postgres 16                  | All relational data |
| `minio`     | MinIO                        | S3-compatible media storage |
| `extractor` | Node + Fastify + Defuddle    | `POST /extract` → clean content + metadata + media |
| `pipeline`  | Python + LangGraph + Langfuse| Crawl → extract → cluster → synthesize → eval → publish; CLI + scheduler |
| `api`       | Python + FastAPI             | Serve feed/story/sources/chat (shares DB models with pipeline) |
| `web`       | Next.js                      | Perplexity-Discover-style UI |
| `langfuse`  | Langfuse (self-hosted)       | LLM tracing / eval scores |

## 4. Components

### A. Crawler (Python)
- Source registry table; each source is an RSS feed or sitemap URL with a trust weight.
- Polite fetching: respects robots.txt, per-domain rate limits, conditional GET (ETag/Last-Modified), dedup by URL + content hash.
- Emits raw HTML + discovered article URLs to the extractor.

### B. Extractor (Node sidecar, Defuddle)
- `POST /extract { url?, html? }` → `{ title, author, published, description, site, domain, lang, image, favicon, content (markdown), wordCount, schemaOrgData, media[] }`.
- Uses `defuddle/node` + `linkedom`. Markdown output (`markdown: true`).
- `media[]` = images/embeds discovered in content (src, alt/caption, dimensions when available).

### C. Cluster (no embeddings)
1. Candidate generation: SimHash on normalized (title + lead) for near-dup buckets; TF-IDF cosine within a recent time window (e.g. 48h) above a threshold.
2. LLM confirmation: for candidate groups, ask the pipeline LLM "are these about the same event?" → merge/split into Stories.
3. Assign each source doc to a Story (`primary` for the highest-trust/earliest, `supporting` for others).

### D. Synthesis (LangGraph)
- Input: a Story + its N source documents (markdown + metadata).
- Output: `title`, `dek`, `body_markdown` with inline citation markers `[n]`, `category`, selected `hero_media`, per-marker citation map.
- Rules: original phrasing (no copying), every non-trivial claim carries ≥1 citation marker, only facts supported by sources, carry forward best available media with attribution.

### E. Eval / Guardrail ("harness")
- Nodes scored 0–1 and gated:
  - **Faithfulness** — claims supported by cited sources.
  - **Citation accuracy** — every marker resolves to a real source whose text supports the claim; no fabricated/misattributed citations.
  - **Originality** — low verbatim overlap with sources (anti-plagiarism via n-gram overlap).
  - **Safety** — PII / toxicity / prompt-injection screen.
- Conditional edge: pass → `publish`; fail → `revise` (loop up to N) → else hold as `draft`.
- All traces + scores recorded in Langfuse.

### F. Storage
- Postgres (schema §5). Media in MinIO; DB stores `stored_url` + metadata.

### G. API (FastAPI)
- `GET /feed?category=&tab=for_you|top&page=` → cards.
- `GET /posts/{slug}` → full article + citations + sources + media.
- `GET /sources`, `GET /categories`.
- `POST /chat/{post_slug}` (SSE stream) — chat over the article's sources, user-supplied LLM config.
- `POST /interests` — store selected categories (cookie/session).

### H. Chat (RAG over sources)
- Retrieves the article's source documents (already stored), supplies them as grounded context, answers with citations. Uses chat-scope LLM config.

### I. Frontend (Next.js)
- See §6.

## 5. Database schema

```
sources(id, name, homepage_url, feed_url, type[rss|sitemap], favicon_url,
        trust_weight, active, etag, last_modified, created_at)

source_documents(id, source_id→sources, url UNIQUE, title, author, published_at,
        lead_image_url, content_markdown, excerpt, lang, word_count,
        schema_org jsonb, simhash bigint, content_hash, fetched_at)

media_assets(id, source_document_id→, story_id→, original_url, stored_url,
        kind[image|video|embed], width, height, caption, attribution, created_at)

stories(id, slug UNIQUE, category, status[draft|published], cluster_key,
        source_count, created_at, published_at)

story_sources(story_id→, source_document_id→, role[primary|supporting],
        PRIMARY KEY(story_id, source_document_id))

posts(id, story_id→ UNIQUE, slug UNIQUE, title, dek, body_markdown,
        hero_media_id→media_assets, category, reading_time, model_used,
        created_at, published_at)

citations(id, post_id→, marker int, source_document_id→, supporting_quote,
        char_start, char_end)

eval_runs(id, post_id→, faithfulness, citation_accuracy, originality,
        safety_flags jsonb, passed bool, langfuse_trace_id, created_at)

chat_sessions(id, post_id→, llm_config jsonb, created_at)
chat_messages(id, session_id→, role, content, citations jsonb, created_at)

llm_configs(id, scope[pipeline|chat], base_url, model, api_key_ref,
        params jsonb, label, created_at)
```

Categories enum: `tech_science, business, arts_culture, sports, entertainment`.

## 6. Frontend theme & components

**Stack:** Next.js (App Router) + Tailwind + shadcn/ui (Radix) + Lucide + TanStack Query.

**Theme tokens (dark):**
- Background near-black (`zinc-950`), layered card surfaces.
- **Serif headlines** → Newsreader (or Source Serif 4 Display).
- **Sans body/UI** → Inter (or Geist). **Mono** → JetBrains Mono.
- Icons → Lucide (matches Discover's line-icon set).

**Components (v1):**
- `TopNav` — Discover, For You / Top tabs, Topics dropdown, Share.
- `DiscoverFeed` — asymmetric grid: 1 hero + 3-up cards + horizontal feature rows.
- `StoryCard` — image, serif title, dek, source-avatar stack + "N sources", like/more.
- `StoryPage` — hero media, cited body, `CitationChip`/`CitationPopover`, `SourcesList`, `ChatPanel`.
- `CategoryFilter`, `InterestPicker` ("Make it yours").

**Cut for v1:** Weather, Market Outlook, Trending Companies sidebar widgets.

## 7. First milestone (thin end-to-end slice)

One category → curate ~8 RSS sources → crawl → Defuddle extract → cluster into stories → synthesize 1 cited article/story → eval/guardrail gate → publish → Discover feed + Story page + chat. Then scale sources/categories and add the scheduler.

## 8. Out of scope (v1)

Finance/weather widgets; mobile apps; user accounts/auth beyond session interests; multi-language synthesis; paid source APIs.
