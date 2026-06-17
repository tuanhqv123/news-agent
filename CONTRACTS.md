# CONTRACTS — single source of truth for parallel work

Everyone codes against this file. Do not diverge. If you must change a shape,
update this file in your PR so others can see it.

## Repo layout & ownership (avoid collisions)

```
extractor/          → OWNED BY: Extractor agent      (Node + Defuddle)
web/                → OWNED BY: Frontend agent        (Next.js)
pipeline/newsagent/
  config.py         → SHARED (already written, do not edit)
  llm.py            → SHARED (already written, do not edit)
  db/models.py      → SHARED (already written, do not edit — the schema)
  db/session.py     → SHARED (already written, do not edit)
  crawl/            → OWNED BY: Pipeline-Ingest agent
  extract/          → OWNED BY: Pipeline-Ingest agent
  storage.py        → OWNED BY: Pipeline-Ingest agent  (MinIO media re-host)
  cluster/          → OWNED BY: Pipeline-Ingest agent
  synthesize/       → OWNED BY: Pipeline-Synthesis agent
  evaluate/         → OWNED BY: Pipeline-Synthesis agent
  graph.py          → OWNED BY: Pipeline-Synthesis agent  (LangGraph)
  api/              → OWNED BY: API agent
  cli.py            → OWNED BY: API agent  (init-db, run-once, scheduler)
  seeds.py          → OWNED BY: Pipeline-Ingest agent  (seed sources)
tests/              → each agent adds tests for its own module
```

Shared modules are already written. Import them; don't modify them. If something
is genuinely missing from a shared module, note it in your final report rather
than editing it (prevents merge conflicts).

## Categories (fixed)

| key             | label          | lucide icon          |
|-----------------|----------------|----------------------|
| tech_science    | Tech & Science | `cpu`                |
| business        | Business       | `circle-dollar-sign` |
| arts_culture    | Arts & Culture | `palette`            |
| sports          | Sports         | `trophy`             |
| entertainment   | Entertainment  | `tv`                 |

---

## Extractor sidecar HTTP API (Node, port 8080)

`GET /health` → `200 {"status":"ok"}`

`POST /extract`
Request: `{ "url": "https://..." }`  (or `{ "html": "<...>", "url": "https://..." }`)
Response `200`:
```json
{
  "url": "https://example.com/article",
  "title": "Article title",
  "author": "Jane Doe",
  "published": "2026-06-15T10:00:00Z",
  "description": "summary",
  "site": "Example",
  "domain": "example.com",
  "lang": "en",
  "image": "https://example.com/lead.jpg",
  "favicon": "https://example.com/favicon.ico",
  "content": "# markdown content with images ...",
  "wordCount": 812,
  "schemaOrgData": { },
  "media": [
    { "url": "https://example.com/p1.jpg", "kind": "image", "caption": "alt text", "width": 1200, "height": 800 }
  ]
}
```
On failure: `422 {"error":"could not extract", "detail":"..."}`.
Implementation: `defuddle/node` + `linkedom`, `{ markdown: true }`. `media[]` is
parsed from the extracted content (images/iframes), `kind ∈ image|video|embed`.

---

## Backend REST API (FastAPI, port 8000)

All responses JSON. Times are ISO-8601 UTC. CORS: allow `http://localhost:3000`.

### `GET /categories`
```json
[{ "key": "tech_science", "label": "Tech & Science", "icon": "cpu" }, ...]
```

### `GET /feed?category={key|all}&tab={for_you|top}&page=1&page_size=20`
Only `published` posts. `tab=top` sorts by source_count desc then recency;
`for_you` by recency (later: personalized by interests cookie).
```json
{
  "items": [ FeedCard ],
  "page": 1, "page_size": 20, "has_more": true
}
```
**FeedCard:**
```json
{
  "slug": "chinese-ai-stocks-surge",
  "title": "Chinese AI stocks surge as export ban reshuffles global AI",
  "dek": "Anthropic sent staff to Washington for talks ...",
  "category": "tech_science",
  "hero_image": "http://localhost:9000/media/ab12.jpg",
  "source_count": 72,
  "sources_preview": [
    { "name": "Reuters", "domain": "reuters.com", "favicon": "https://..." }
  ],
  "published_at": "2026-06-15T19:00:00Z",
  "reading_time": 4
}
```

### `GET /posts/{slug}` → **PostDetail**
```json
{
  "slug": "chinese-ai-stocks-surge",
  "title": "...",
  "dek": "...",
  "category": "tech_science",
  "body_markdown": "Anthropic sent staff to Washington [1]. Chinese AI rallied [2][3].",
  "hero": { "url": "http://localhost:9000/media/ab12.jpg", "caption": "...", "attribution": "Reuters" },
  "reading_time": 4,
  "published_at": "2026-06-15T19:00:00Z",
  "model_used": "gpt-4o-mini",
  "citations": [
    {
      "marker": 1,
      "supporting_quote": "Anthropic confirmed it sent staff...",
      "source": {
        "id": 12, "title": "...", "url": "https://reuters.com/...",
        "domain": "reuters.com", "favicon": "https://...",
        "author": "Jane Doe", "published_at": "2026-06-15T16:00:00Z"
      }
    }
  ],
  "sources": [
    { "id": 12, "title": "...", "url": "...", "domain": "reuters.com",
      "favicon": "...", "author": "...", "published_at": "...", "role": "primary" }
  ]
}
```
`body_markdown` contains inline citation markers like `[1]`, `[2]`. Markers map
to `citations[].marker`. Frontend renders markers as hover chips.

### `GET /sources`
```json
[{ "id": 1, "name": "Reuters", "domain": "reuters.com", "favicon": "...", "homepage_url": "..." }]
```

### `POST /chat/{slug}`  (Server-Sent Events stream)
Request:
```json
{
  "message": "What did Anthropic say?",
  "history": [{ "role": "user", "content": "..." }, { "role": "assistant", "content": "..." }],
  "llm": { "base_url": "https://...", "api_key": "sk-...", "model": "gpt-4o-mini" }
}
```
`llm` is optional (falls back to server CHAT_LLM_* defaults). Response is
`text/event-stream`:
```
data: {"delta":"Anthropic "}
data: {"delta":"said ..."}
data: {"done":true,"citations":[{"marker":1,"url":"...","domain":"..."}]}
```
Chat answers are grounded ONLY in the post's stored source documents (RAG over
`story_sources` content_markdown) and must cite with `[n]` markers.

### `POST /interests`
Request `{ "categories": ["tech_science","business"] }` → `{ "ok": true }`
(stores in an httponly cookie/session for now).

---

## Environment variables

See `.env.example`. Key ones: `DATABASE_URL`, `EXTRACTOR_URL`, `MINIO_*`,
`PIPELINE_LLM_*`, `CHAT_LLM_*`, `NEXT_PUBLIC_API_URL`, cluster + eval thresholds.

## Orchestration entrypoints (function signatures — conform exactly)

These are the seams between the parallel modules. Implement them with EXACTLY
these names/signatures so `cli.py` can wire the pipeline together.

```python
# newsagent/crawl/crawler.py
def crawl_all() -> list[int]:
    """Fetch all active sources, extract + store new source_documents.
    Returns the list of newly-created SourceDocument ids."""

# newsagent/extract/client.py
@dataclass
class ExtractResult:  # mirrors the extractor HTTP response
    url: str; title: str | None; author: str | None; published: str | None
    description: str | None; site: str | None; domain: str | None; lang: str | None
    image: str | None; favicon: str | None; content: str | None
    word_count: int | None; schema_org: dict | None; media: list[dict]
def extract(url: str) -> ExtractResult | None: ...

# newsagent/storage.py
def rehost_image(original_url: str, *, source_document_id: int | None = None,
                 story_id: int | None = None, caption: str | None = None,
                 attribution: str | None = None) -> str | None:
    """Download original_url, upload to MinIO, return public stored_url."""

# newsagent/cluster/clusterer.py
def cluster_recent() -> list[int]:
    """Group unclustered recent source_documents into stories.
    Returns story ids that are newly ready for synthesis (status=draft, no post)."""

# newsagent/graph.py  (LangGraph: synthesize -> evaluate -> revise? -> publish)
def run_story(story_id: int) -> int | None:
    """Synthesize a cited Post for the story, run eval/guardrail gate,
    publish if it passes (sets story+post published_at). Returns post id or None."""
```

`cli.py` provides: `init-db`, `run-once` (crawl_all → cluster_recent →
run_story for each ready story), `scheduler` (loop run-once every
`SCHEDULER_INTERVAL_MINUTES`).

## Search-driven discovery (SearXNG + trending) — module contracts

New ingestion path that COMBINES with the existing RSS crawler. A `Candidate` is
a plain dict flowing between these modules:

```python
Candidate = {
  "url": str, "title": str, "content": str | None,   # content = search snippet
  "published": str | None,                            # ISO-8601 if known
  "domain": str, "category": str | None,              # category hint (5-enum) or None
  "engines": list[str],                               # search engines that returned it
  "score": float | None,                              # SearXNG relevance score
  "thumbnail": str | None,
}
```

```python
# newsagent/trending/trending.py   (OWNER: Trending agent)
def trending_queries() -> list[dict]:
    """Hot topics to search now. Each: {"query": str, "category": str|None}.
    Sources: Google Trends daily RSS (geo=settings.trending_geo), optional LLM
    expansion per category. Robust to endpoint failure (return what works)."""
def breaking_urls() -> list[dict]:
    """Breaking-article Candidates from Google News RSS + GDELT DOC API
    (timespan=1d). Returns Candidate dicts (engines=["google-news"]/["gdelt"])."""

# newsagent/search/searxng.py      (OWNER: Search agent)
def search_news(query: str, *, category: str = "news", time_range: str | None = None,
                language: str | None = None, pages: int = 1) -> list[dict]:
    """Query SearXNG JSON API at settings.searxng_url. Returns Candidate dicts."""

# newsagent/evaluate/source_eval.py   (OWNER: SourceEval agent)
def select_candidates(candidates: list[dict], *, limit: int) -> list[dict]:
    """Dedup (by url + normalized title), drop paywalled/junk domains, then score
    each on credibility + relevance + freshness + engine-consensus (heuristic +
    one batched LLM judge) and return the top `limit`, each with added keys:
    {"credibility": float, "relevance": float, "freshness": float, "select_score": float}."""

# newsagent/search/ingest.py       (OWNER: Search agent)
def get_or_create_source(domain: str, *, name: str | None = None,
                         homepage_url: str | None = None, trust_weight: float = 1.0) -> int:
    """Return a Source id for `domain`, creating it if absent (feed_url is the
    homepage for search-origin sources). Idempotent."""
def ingest_candidates(candidates: list[dict]) -> list[int]:
    """For each selected Candidate: skip if url already stored; get_or_create_source
    by domain; extract via newsagent.extract.client.extract(url); store a
    SourceDocument (+ re-host media via newsagent.storage.rehost_image). Returns
    new SourceDocument ids."""

# newsagent/search/searcher.py     (OWNER: Search agent)
def discover_and_ingest() -> list[int]:
    """Orchestrate: trending_queries() + breaking_urls() -> search_news() per query
    -> merge/dedup Candidates -> select_candidates(limit=settings.search_max_articles_per_cycle)
    -> ingest_candidates(). Returns new SourceDocument ids. Trace with langfuse."""
```

`cli.run_once` will call BOTH `crawl_all()` (RSS) and `discover_and_ingest()`
(search) before clustering. Search-origin docs get a Source auto-created by domain.

## Langfuse observability conventions (OWNER: Observability agent)

- Add `newsagent/observability/scoring.py`:
  - `def push_scores(scores: dict[str, float], *, comment: str | None = None) -> None`
    — attach NUMERIC scores to the CURRENT langfuse trace (resolve trace id from
    the cached `langfuse_handler()`); no-op if langfuse disabled.
  - `def run_config(name: str) -> dict` — return a LangChain `config` dict with the
    langfuse callback AND `run_name=name` + `tags`, so spans are clearly labeled.
- Every LLM call passes a clear `run_name`: `clustering`, `synthesis`,
  `quality-judge`, `source-eval`, `trending-queries`, `chat`.
- After eval, push EvalResult scores (`faithfulness`, `writing_quality`,
  `citation_accuracy`, `originality`) as Langfuse scores on the story's trace.

## Conventions

- Python: SQLAlchemy 2.0 typed models, `session_scope()` for writes,
  `httpx` for HTTP, `tenacity` for retries. Format with ruff (line length 100).
- Slugs via `python-slugify`, deduped with a numeric suffix.
- Media: re-host every kept image to MinIO via `storage.py`; store `stored_url`
  using `MINIO_PUBLIC_URL` base so the browser can load it.
- Frontend: Next.js App Router, Tailwind, shadcn/ui, Lucide, TanStack Query.
  Read API base from `process.env.NEXT_PUBLIC_API_URL`. Dark theme, serif
  headlines (Newsreader), sans body (Inter).
