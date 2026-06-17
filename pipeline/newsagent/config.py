"""Central configuration. All values come from environment variables (.env)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    database_url: str = Field(
        default="postgresql+psycopg://news:news@localhost:5432/news",
        alias="DATABASE_URL",
    )

    # Image hosting.
    # provider: "r2" (Cloudflare R2, S3-compatible CDN) | "proxy" (our /img endpoint)
    #           | "freeimage" | "imgbb" | "catbox" | "none" (hot-link)
    image_host_provider: str = Field(default="proxy", alias="IMAGE_HOST_PROVIDER")
    # Browser-reachable API base, used to build proxied image URLs.
    public_api_url: str = Field(default="http://localhost:8000", alias="PUBLIC_API_URL")
    # Cloudflare R2 (S3-compatible). Endpoint = https://<account>.r2.cloudflarestorage.com
    r2_account_id: str = Field(default="", alias="R2_ACCOUNT_ID")
    r2_access_key_id: str = Field(default="", alias="R2_ACCESS_KEY_ID")
    r2_secret_access_key: str = Field(default="", alias="R2_SECRET_ACCESS_KEY")
    r2_bucket: str = Field(default="news-media", alias="R2_BUCKET")
    r2_public_url: str = Field(default="", alias="R2_PUBLIC_URL")  # e.g. https://pub-xxxx.r2.dev
    freeimage_api_key: str = Field(
        default="6d207e02198a847aa98d0a2a901485a5", alias="FREEIMAGE_API_KEY"
    )
    imgbb_api_key: str = Field(default="", alias="IMGBB_API_KEY")

    # Extractor sidecar
    extractor_url: str = Field(default="http://localhost:8080", alias="EXTRACTOR_URL")

    # SearXNG metasearch + trending discovery
    searxng_url: str = Field(default="http://searxng:8080", alias="SEARXNG_URL")
    trending_geo: str = Field(default="US", alias="TRENDING_GEO")
    search_language: str = Field(default="en", alias="SEARCH_LANGUAGE")
    search_time_range: str = Field(default="day", alias="SEARCH_TIME_RANGE")
    search_max_articles_per_cycle: int = Field(default=40, alias="SEARCH_MAX_ARTICLES_PER_CYCLE")
    search_freshness_hours: int = Field(default=48, alias="SEARCH_FRESHNESS_HOURS")

    # Pipeline LLM (OpenAI-compatible)
    pipeline_llm_base_url: str = Field(
        default="https://api.openai.com/v1", alias="PIPELINE_LLM_BASE_URL"
    )
    pipeline_llm_api_key: str = Field(default="", alias="PIPELINE_LLM_API_KEY")
    pipeline_llm_model: str = Field(default="gpt-4o-mini", alias="PIPELINE_LLM_MODEL")

    # Chat LLM defaults (end users may override per request)
    chat_llm_base_url: str = Field(default="https://api.openai.com/v1", alias="CHAT_LLM_BASE_URL")
    chat_llm_api_key: str = Field(default="", alias="CHAT_LLM_API_KEY")
    chat_llm_model: str = Field(default="gpt-4o-mini", alias="CHAT_LLM_MODEL")

    # Disable reasoning "thinking" output on reasoning models (Qwen3, etc.) so
    # responses are clean JSON/prose. Sent as vLLM chat_template_kwargs.
    llm_disable_thinking: bool = Field(default=True, alias="LLM_DISABLE_THINKING")

    # Clustering thresholds
    cluster_simhash_max_hamming: int = Field(default=8, alias="CLUSTER_SIMHASH_MAX_HAMMING")
    cluster_tfidf_min_cosine: float = Field(default=0.45, alias="CLUSTER_TFIDF_MIN_COSINE")
    cluster_window_hours: int = Field(default=48, alias="CLUSTER_WINDOW_HOURS")

    # Eval / guardrail gate
    eval_min_faithfulness: float = Field(default=0.7, alias="EVAL_MIN_FAITHFULNESS")
    eval_min_citation_accuracy: float = Field(default=0.8, alias="EVAL_MIN_CITATION_ACCURACY")
    eval_max_verbatim_overlap: float = Field(default=0.25, alias="EVAL_MAX_VERBATIM_OVERLAP")
    eval_min_quality: float = Field(default=0.7, alias="EVAL_MIN_QUALITY")
    eval_min_body_chars: int = Field(default=350, alias="EVAL_MIN_BODY_CHARS")
    synthesis_max_revisions: int = Field(default=2, alias="SYNTHESIS_MAX_REVISIONS")

    # Langfuse (optional)
    langfuse_host: str = Field(default="", alias="LANGFUSE_HOST")
    langfuse_public_key: str = Field(default="", alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: str = Field(default="", alias="LANGFUSE_SECRET_KEY")

    # Crawler
    crawl_per_source_cap: int = Field(default=15, alias="CRAWL_PER_SOURCE_CAP")

    # Synthesis concurrency (parallel stories per cycle)
    synth_concurrency: int = Field(default=6, alias="SYNTH_CONCURRENCY")

    # Scheduler
    scheduler_interval_minutes: int = Field(default=30, alias="SCHEDULER_INTERVAL_MINUTES")

    @property
    def langfuse_enabled(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
