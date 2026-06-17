// Types mirror CONTRACTS.md "Backend REST API" shapes exactly.

export type CategoryKey =
  | "tech_science"
  | "business"
  | "arts_culture"
  | "sports"
  | "entertainment";

export interface Category {
  key: CategoryKey;
  label: string;
  icon: string; // lucide icon name
}

export interface SourcePreview {
  name: string;
  domain: string;
  favicon?: string | null;
}

export interface FeedCard {
  slug: string;
  title: string;
  dek: string;
  category: CategoryKey;
  hero_image: string | null;
  source_count: number;
  sources_preview: SourcePreview[];
  published_at: string;
  reading_time: number;
}

export interface FeedResponse {
  items: FeedCard[];
  page: number;
  page_size: number;
  has_more: boolean;
}

export interface CitationSource {
  id: number;
  title: string;
  url: string;
  domain: string;
  favicon?: string | null;
  author?: string | null;
  published_at?: string | null;
}

export interface Citation {
  marker: number;
  supporting_quote: string;
  source: CitationSource;
}

export interface Source {
  id: number;
  title: string;
  url: string;
  domain: string;
  favicon?: string | null;
  author?: string | null;
  published_at?: string | null;
  role: "primary" | "supporting";
}

export interface Hero {
  url: string | null;
  caption?: string | null;
  attribution?: string | null;
}

export interface PostDetail {
  slug: string;
  title: string;
  dek: string;
  category: CategoryKey;
  body_markdown: string;
  hero: Hero;
  reading_time: number;
  published_at: string;
  model_used: string;
  citations: Citation[];
  sources: Source[];
}

// Chat (POST /chat/{slug})
export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface LlmConfig {
  base_url?: string;
  api_key?: string;
  model?: string;
}

export interface ChatRequest {
  message: string;
  history: ChatMessage[];
  llm?: LlmConfig;
}

export interface ChatCitation {
  marker: number;
  url: string;
  domain: string;
}

// SSE event payloads
export interface ChatDeltaEvent {
  delta: string;
}
export interface ChatDoneEvent {
  done: true;
  citations?: ChatCitation[];
}
export type ChatEvent = ChatDeltaEvent | ChatDoneEvent;
