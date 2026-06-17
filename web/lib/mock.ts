import type { FeedCard, PostDetail } from "./types";

// Bundled demo data so the UI renders fully with zero backend.
// Themed like the Perplexity Discover reference screenshots.

const img = (id: string) =>
  `https://images.unsplash.com/${id}?auto=format&fit=crop&w=1200&q=70`;

export const MOCK_FEED: FeedCard[] = [
  {
    slug: "chinese-ai-stocks-surge",
    title: "Chinese AI stocks surge as export ban reshuffles the global chip race",
    dek: "Beijing-listed AI firms rallied after Washington tightened curbs, with analysts warning the bloc could accelerate a homegrown silicon push.",
    category: "tech_science",
    hero_image: img("photo-1518770660439-4636190af475"),
    source_count: 72,
    sources_preview: [
      { name: "Reuters", domain: "reuters.com" },
      { name: "Bloomberg", domain: "bloomberg.com" },
      { name: "The Verge", domain: "theverge.com" },
      { name: "Financial Times", domain: "ft.com" },
    ],
    published_at: "2026-06-15T19:00:00Z",
    reading_time: 4,
  },
  {
    slug: "fusion-startup-net-energy",
    title: "Fusion startup reports record net energy gain in compact reactor test",
    dek: "The milestone, if independently confirmed, would mark a turning point for commercial fusion timelines.",
    category: "tech_science",
    hero_image: img("photo-1451187580459-43490279c0fa"),
    source_count: 41,
    sources_preview: [
      { name: "Nature", domain: "nature.com" },
      { name: "MIT Tech Review", domain: "technologyreview.com" },
      { name: "Ars Technica", domain: "arstechnica.com" },
    ],
    published_at: "2026-06-15T16:30:00Z",
    reading_time: 6,
  },
  {
    slug: "central-banks-rate-pause",
    title: "Central banks signal a coordinated pause as inflation cools worldwide",
    dek: "Policymakers across three continents hinted that the hiking cycle may be over, sending bond yields lower.",
    category: "business",
    hero_image: img("photo-1611974789855-9c2a0a7236a3"),
    source_count: 58,
    sources_preview: [
      { name: "Bloomberg", domain: "bloomberg.com" },
      { name: "WSJ", domain: "wsj.com" },
      { name: "CNBC", domain: "cnbc.com" },
    ],
    published_at: "2026-06-15T14:10:00Z",
    reading_time: 5,
  },
  {
    slug: "biennale-ai-art-debate",
    title: "AI-made canvas wins top prize, reigniting the authorship debate at the Biennale",
    dek: "The jury's choice split the art world over what authorship means when the brush is an algorithm.",
    category: "arts_culture",
    hero_image: img("photo-1460661419201-fd4cecdf8a8b"),
    source_count: 33,
    sources_preview: [
      { name: "The Guardian", domain: "theguardian.com" },
      { name: "Artnet", domain: "artnet.com" },
    ],
    published_at: "2026-06-15T12:45:00Z",
    reading_time: 4,
  },
  {
    slug: "underdog-club-champions-league",
    title: "Underdog club stuns favorites to reach first Champions League final",
    dek: "A stoppage-time winner sealed an improbable run that has captivated neutral fans across the continent.",
    category: "sports",
    hero_image: img("photo-1517466787929-bc90951d0974"),
    source_count: 64,
    sources_preview: [
      { name: "ESPN", domain: "espn.com" },
      { name: "BBC Sport", domain: "bbc.com" },
      { name: "The Athletic", domain: "theathletic.com" },
    ],
    published_at: "2026-06-15T11:20:00Z",
    reading_time: 3,
  },
  {
    slug: "streaming-merger-studio",
    title: "Streaming giants near a merger that could redraw Hollywood's map",
    dek: "A combined catalog would rival the largest libraries in the world — if regulators allow it.",
    category: "entertainment",
    hero_image: img("photo-1489599849927-2ee91cede3ba"),
    source_count: 47,
    sources_preview: [
      { name: "Variety", domain: "variety.com" },
      { name: "Deadline", domain: "deadline.com" },
      { name: "THR", domain: "hollywoodreporter.com" },
    ],
    published_at: "2026-06-15T09:55:00Z",
    reading_time: 5,
  },
  {
    slug: "ocean-carbon-discovery",
    title: "Deep-sea survey uncovers a vast, overlooked ocean carbon sink",
    dek: "Researchers say the finding could reshape climate models and the math behind net-zero targets.",
    category: "tech_science",
    hero_image: img("photo-1559827260-dc66d52bef19"),
    source_count: 29,
    sources_preview: [
      { name: "Science", domain: "science.org" },
      { name: "National Geographic", domain: "nationalgeographic.com" },
    ],
    published_at: "2026-06-14T22:00:00Z",
    reading_time: 7,
  },
  {
    slug: "indie-game-record-launch",
    title: "Tiny indie studio's launch breaks records, outselling AAA rivals",
    dek: "Built by a team of seven, the game topped global charts within hours of release.",
    category: "entertainment",
    hero_image: img("photo-1542751371-adc38448a05e"),
    source_count: 38,
    sources_preview: [
      { name: "IGN", domain: "ign.com" },
      { name: "Polygon", domain: "polygon.com" },
      { name: "Kotaku", domain: "kotaku.com" },
    ],
    published_at: "2026-06-14T18:30:00Z",
    reading_time: 4,
  },
];

export const MOCK_POST: PostDetail = {
  slug: "chinese-ai-stocks-surge",
  title:
    "Chinese AI stocks surge as export ban reshuffles the global chip race",
  dek: "Beijing-listed AI firms rallied after Washington tightened curbs, with analysts warning the bloc could accelerate a homegrown silicon push that reshapes the global market.",
  category: "tech_science",
  hero: {
    url: img("photo-1518770660439-4636190af475"),
    caption: "Semiconductor wafers on a fabrication line.",
    attribution: "Reuters",
  },
  reading_time: 4,
  published_at: "2026-06-15T19:00:00Z",
  model_used: "gpt-4o-mini",
  body_markdown: `Shares of China's leading artificial-intelligence companies climbed sharply on Monday after Washington unveiled the broadest set of chip export restrictions to date, a move that paradoxically lifted domestic firms positioned to fill the gap [1]. The Hang Seng Tech Index closed up more than four percent, its best single session in months [2].

The new rules expand the list of advanced processors that cannot be shipped to Chinese buyers without a license, and for the first time target a category of mid-tier accelerators that had previously slipped through [1][3]. Analysts said the curbs effectively hand domestic chipmakers a captive market [3].

## Why investors rallied on a ban

On its face, an export ban should hurt firms that depend on foreign hardware. But traders bet that the restrictions would accelerate Beijing's long-running drive toward self-sufficiency, channeling state subsidies and procurement toward homegrown alternatives [4]. "This is a forcing function," one Hong Kong–based fund manager said [4].

Several brokerages upgraded domestic semiconductor names within hours, citing an expanded addressable market and the prospect of preferential government contracts [2][5].

## Anthropic and the Washington talks

In a parallel development, the AI lab Anthropic confirmed it had sent staff to Washington for discussions with policymakers about the contours of the new rules [6]. The company declined to characterize the substance of the meetings, but people familiar with the talks said export policy and compute access were on the agenda [6].

The episode underscores how AI firms have become central to a geopolitical contest that increasingly runs through silicon. Industry groups warned that fragmenting the market could raise costs and slow research on both sides of the Pacific [5].

## What comes next

Implementation details remain unsettled, and a public comment period could soften the final rules [3]. For now, markets have rendered an early verdict: in a bifurcating world, the companies best placed to serve a walled-off market stand to gain [2].`,
  citations: [
    {
      marker: 1,
      supporting_quote:
        "The United States announced its broadest set of semiconductor export restrictions to date on Monday.",
      source: {
        id: 12,
        title: "US unveils sweeping new chip export curbs targeting China",
        url: "https://www.reuters.com/technology/us-chip-export-curbs-china",
        domain: "reuters.com",
        author: "Jane Doe",
        published_at: "2026-06-15T16:00:00Z",
      },
    },
    {
      marker: 2,
      supporting_quote:
        "The Hang Seng Tech Index jumped more than 4% in its strongest session in months.",
      source: {
        id: 18,
        title: "China tech stocks rally as traders bet on self-sufficiency push",
        url: "https://www.bloomberg.com/news/china-tech-stocks-rally",
        domain: "bloomberg.com",
        author: "Wei Zhang",
        published_at: "2026-06-15T17:20:00Z",
      },
    },
    {
      marker: 3,
      supporting_quote:
        "The rules for the first time cover a class of mid-tier AI accelerators previously exempt.",
      source: {
        id: 21,
        title: "Inside the new export rules: what's covered and what isn't",
        url: "https://www.theverge.com/chip-export-rules-explained",
        domain: "theverge.com",
        author: "Sam Okoye",
        published_at: "2026-06-15T18:05:00Z",
      },
    },
    {
      marker: 4,
      supporting_quote:
        "'This is a forcing function for domestic chips,' a Hong Kong fund manager said.",
      source: {
        id: 27,
        title: "Why a ban became a buy signal for Chinese chipmakers",
        url: "https://www.ft.com/content/ban-buy-signal-china-chips",
        domain: "ft.com",
        author: "Priya Nair",
        published_at: "2026-06-15T18:40:00Z",
      },
    },
    {
      marker: 5,
      supporting_quote:
        "Industry groups cautioned that a fragmented market could raise costs and slow research.",
      source: {
        id: 33,
        title: "Chip industry warns of fragmentation costs from new curbs",
        url: "https://www.cnbc.com/chip-industry-fragmentation-warning",
        domain: "cnbc.com",
        author: "Marco Rossi",
        published_at: "2026-06-15T18:15:00Z",
      },
    },
    {
      marker: 6,
      supporting_quote:
        "Anthropic confirmed it sent staff to Washington to discuss the new export framework.",
      source: {
        id: 41,
        title: "Anthropic sends staff to Washington amid export-policy talks",
        url: "https://www.wsj.com/tech/ai/anthropic-washington-talks",
        domain: "wsj.com",
        author: "Dana Lee",
        published_at: "2026-06-15T17:50:00Z",
      },
    },
  ],
  sources: [
    {
      id: 12,
      title: "US unveils sweeping new chip export curbs targeting China",
      url: "https://www.reuters.com/technology/us-chip-export-curbs-china",
      domain: "reuters.com",
      author: "Jane Doe",
      published_at: "2026-06-15T16:00:00Z",
      role: "primary",
    },
    {
      id: 18,
      title: "China tech stocks rally as traders bet on self-sufficiency push",
      url: "https://www.bloomberg.com/news/china-tech-stocks-rally",
      domain: "bloomberg.com",
      author: "Wei Zhang",
      published_at: "2026-06-15T17:20:00Z",
      role: "supporting",
    },
    {
      id: 21,
      title: "Inside the new export rules: what's covered and what isn't",
      url: "https://www.theverge.com/chip-export-rules-explained",
      domain: "theverge.com",
      author: "Sam Okoye",
      published_at: "2026-06-15T18:05:00Z",
      role: "supporting",
    },
    {
      id: 27,
      title: "Why a ban became a buy signal for Chinese chipmakers",
      url: "https://www.ft.com/content/ban-buy-signal-china-chips",
      domain: "ft.com",
      author: "Priya Nair",
      published_at: "2026-06-15T18:40:00Z",
      role: "supporting",
    },
    {
      id: 33,
      title: "Chip industry warns of fragmentation costs from new curbs",
      url: "https://www.cnbc.com/chip-industry-fragmentation-warning",
      domain: "cnbc.com",
      author: "Marco Rossi",
      published_at: "2026-06-15T18:15:00Z",
      role: "supporting",
    },
    {
      id: 41,
      title: "Anthropic sends staff to Washington amid export-policy talks",
      url: "https://www.wsj.com/tech/ai/anthropic-washington-talks",
      domain: "wsj.com",
      author: "Dana Lee",
      published_at: "2026-06-15T17:50:00Z",
      role: "supporting",
    },
  ],
};

export function mockPostFromFeed(slug: string): PostDetail {
  const card = MOCK_FEED.find((c) => c.slug === slug);
  if (!card || slug === MOCK_POST.slug) return MOCK_POST;
  // Build a lightweight detail from a feed card for any other slug.
  return {
    ...MOCK_POST,
    slug: card.slug,
    title: card.title,
    dek: card.dek,
    category: card.category,
    hero: {
      url: card.hero_image,
      caption: card.title,
      attribution: card.sources_preview[0]?.name ?? null,
    },
    reading_time: card.reading_time,
    published_at: card.published_at,
  };
}
