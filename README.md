# news-agent

An automated AI news engine that **crawls** many news sources, **extracts** clean
content + media, **clusters** the articles that cover the *same story*,
**synthesizes** one original rewritten article with **inline citations**,
**evaluates / guardrails** it, and **publishes** to a Perplexity-Discover-style
website — with **chat over each article**. Runs fully locally via Docker.

> Reference / study target: Perplexity **Discover**.

## How it works

```
Scheduler → Crawler → Extractor → Cluster → Synthesis → Eval/Guardrail → Publish
  (cron)    (RSS/      (Defuddle    (lexical   (rewrite +   (faithfulness,    (gate)
           sitemaps)    sidecar)     + LLM)     citations)   citation check,
                                                             safety) → Langfuse
                                            ↓
                          Postgres  +  MinIO (media)  ←  FastAPI  ←  Next.js web
```

- **No embedding model.** Same-story clustering uses lexical similarity
  (SimHash + TF-IDF) plus an LLM confirmation pass.
- **OpenAI-compatible & configurable LLMs.** A pipeline endpoint (operator) and a
  chat endpoint (end-user can override per request).
- **Media is re-hosted** to local MinIO (S3-compatible), not hot-linked.
- **Citations are first-class:** every claim carries `[n]` markers mapped to the
  source it came from; the eval gate rejects fabricated/misattributed citations.

## Services

| Service     | Port            | What |
|-------------|-----------------|------|
| web         | 3000            | Next.js Discover UI |
| api         | 8000            | FastAPI (feed, post, sources, chat) |
| extractor   | 8080            | Node + Defuddle content extractor |
| db          | 5432            | Postgres |
| minio       | 9000 / 9001     | media storage / console |
| langfuse    | 3030 (optional) | LLM tracing (`--profile observability`) |

## Quick start

```bash
cp .env.example .env
# edit .env: set PIPELINE_LLM_BASE_URL / PIPELINE_LLM_API_KEY / PIPELINE_LLM_MODEL
#            (any OpenAI-compatible endpoint: OpenAI, OpenRouter, Ollama, vLLM, ...)

docker compose up --build
```

Then:
- Web UI → http://localhost:3000
- API docs → http://localhost:8000/docs
- MinIO console → http://localhost:9001 (minioadmin / minioadmin)

The `pipeline` service runs `init-db` (creates tables + seeds sources) then the
scheduler loop. To run one cycle manually:

```bash
docker compose run --rm pipeline python -m newsagent.cli run-once
```

Enable Langfuse tracing:

```bash
docker compose --profile observability up --build
# Langfuse UI → http://localhost:3030 (create a project, paste keys into .env)
```

## Repo layout

```
extractor/   Node + Defuddle sidecar (POST /extract → clean markdown + media)
pipeline/    Python: crawl → cluster → synthesize → eval (LangGraph + Langfuse) + FastAPI + CLI
web/         Next.js (App Router) + Tailwind + shadcn/ui + lucide + TanStack Query
docs/        Design spec + Perplexity design reference
CONTRACTS.md Shared API/DB/orchestration contracts (source of truth)
```

## Configuration

All via `.env` (see `.env.example`): database, MinIO, extractor URL, pipeline &
chat LLM endpoints, clustering thresholds, eval gate thresholds, scheduler
interval, optional Langfuse keys.
