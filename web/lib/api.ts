import type {
  Category,
  ChatEvent,
  ChatRequest,
  FeedCard,
  FeedResponse,
  PostDetail,
  Source,
  CategoryKey,
} from "./types";
import { CATEGORIES } from "./categories";
import { MOCK_FEED, mockPostFromFeed } from "./mock";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

const FETCH_TIMEOUT_MS = 4000;

/**
 * Tracks whether the most recent data was served from bundled mock data
 * because the backend was unreachable. The UI shows a "demo data" badge
 * when true. Module-level so any component can read it after a query.
 */
let usingMockData = false;
const listeners = new Set<(v: boolean) => void>();

export function isUsingMockData() {
  return usingMockData;
}

export function subscribeMockState(fn: (v: boolean) => void) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function setMockState(v: boolean) {
  if (usingMockData !== v) {
    usingMockData = v;
    listeners.forEach((l) => l(v));
  }
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), FETCH_TIMEOUT_MS);
  try {
    const res = await fetch(`${API_URL}${path}`, {
      ...init,
      signal: ctrl.signal,
      headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    });
    if (!res.ok) throw new Error(`API ${res.status} for ${path}`);
    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

// ---- Public API with mock fallback. Real API takes precedence. ----

export async function getCategories(): Promise<Category[]> {
  try {
    const data = await apiFetch<Category[]>("/categories");
    setMockState(false);
    return data;
  } catch {
    setMockState(true);
    return CATEGORIES;
  }
}

export interface FeedParams {
  category?: CategoryKey | "all";
  tab?: "for_you" | "top";
  page?: number;
  page_size?: number;
}

export async function getFeed(params: FeedParams = {}): Promise<FeedResponse> {
  const {
    category = "all",
    tab = "for_you",
    page = 1,
    page_size = 20,
  } = params;
  const qs = new URLSearchParams({
    category,
    tab,
    page: String(page),
    page_size: String(page_size),
  });
  try {
    const data = await apiFetch<FeedResponse>(`/feed?${qs.toString()}`);
    setMockState(false);
    return data;
  } catch {
    setMockState(true);
    return mockFeed(category, tab);
  }
}

function mockFeed(
  category: CategoryKey | "all",
  tab: "for_you" | "top"
): FeedResponse {
  let items: FeedCard[] = [...MOCK_FEED];
  if (category !== "all") items = items.filter((c) => c.category === category);
  if (tab === "top") {
    items.sort(
      (a, b) =>
        b.source_count - a.source_count ||
        +new Date(b.published_at) - +new Date(a.published_at)
    );
  } else {
    items.sort(
      (a, b) => +new Date(b.published_at) - +new Date(a.published_at)
    );
  }
  return { items, page: 1, page_size: 20, has_more: false };
}

export async function getPost(slug: string): Promise<PostDetail> {
  try {
    const data = await apiFetch<PostDetail>(`/posts/${encodeURIComponent(slug)}`);
    setMockState(false);
    return data;
  } catch {
    setMockState(true);
    return mockPostFromFeed(slug);
  }
}

export async function getSources(): Promise<Source[]> {
  try {
    const data = await apiFetch<Source[]>("/sources");
    setMockState(false);
    return data;
  } catch {
    setMockState(true);
    return [];
  }
}

export async function saveInterests(
  categories: CategoryKey[]
): Promise<{ ok: boolean }> {
  try {
    const data = await apiFetch<{ ok: boolean }>("/interests", {
      method: "POST",
      body: JSON.stringify({ categories }),
    });
    return data;
  } catch {
    // Persist locally as a graceful fallback.
    if (typeof window !== "undefined") {
      window.localStorage.setItem("interests", JSON.stringify(categories));
    }
    return { ok: true };
  }
}

export function loadLocalInterests(): CategoryKey[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem("interests");
    return raw ? (JSON.parse(raw) as CategoryKey[]) : [];
  } catch {
    return [];
  }
}

/**
 * Stream a chat answer over SSE from POST /chat/{slug}.
 * Yields each parsed event. Falls back to a simulated stream when the
 * backend is unreachable so the demo still works end-to-end.
 */
export async function* streamChat(
  slug: string,
  body: ChatRequest,
  signal?: AbortSignal
): AsyncGenerator<ChatEvent> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}/chat/${encodeURIComponent(slug)}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify(body),
      signal,
    });
    if (!res.ok || !res.body) throw new Error(`chat ${res.status}`);
  } catch (err) {
    // A deliberate user abort must NOT fabricate a demo answer.
    if (signal?.aborted || (err as Error)?.name === "AbortError") return;
    setMockState(true);
    yield* simulateChat(body.message);
    return;
  }

  setMockState(false);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      // SSE frames are separated by blank lines.
      let idx: number;
      while ((idx = buffer.indexOf("\n\n")) !== -1) {
        const frame = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        for (const line of frame.split("\n")) {
          const trimmed = line.trim();
          if (!trimmed.startsWith("data:")) continue;
          const payload = trimmed.slice(5).trim();
          if (!payload || payload === "[DONE]") continue;
          try {
            yield JSON.parse(payload) as ChatEvent;
          } catch {
            // ignore malformed frame
          }
        }
      }
    }
  } catch (err) {
    // Clean stop on abort; surface genuine mid-stream errors silently ending.
    if (signal?.aborted || (err as Error)?.name === "AbortError") return;
    return;
  }
}

async function* simulateChat(message: string): AsyncGenerator<ChatEvent> {
  const answer =
    `Based on the article's sources, the new export rules expand the list of ` +
    `restricted accelerators and, for the first time, cover mid-tier chips [1][3]. ` +
    `Anthropic confirmed it sent staff to Washington to discuss the framework [6], ` +
    `while traders bet the curbs would accelerate China's self-sufficiency push [2][4]. ` +
    `(Demo response — the live backend is not connected.)`;
  void message;
  const tokens = answer.match(/\S+\s*/g) ?? [answer];
  for (const t of tokens) {
    await new Promise((r) => setTimeout(r, 28));
    yield { delta: t };
  }
  yield {
    done: true,
    citations: [
      { marker: 1, url: "https://www.reuters.com", domain: "reuters.com" },
      { marker: 2, url: "https://www.bloomberg.com", domain: "bloomberg.com" },
      { marker: 3, url: "https://www.theverge.com", domain: "theverge.com" },
      { marker: 4, url: "https://www.ft.com", domain: "ft.com" },
      { marker: 6, url: "https://www.wsj.com", domain: "wsj.com" },
    ],
  };
}
