import Fastify from 'fastify';
import { parseHTML } from 'linkedom';
import { Defuddle } from 'defuddle/node';

const PORT = Number(process.env.PORT) || 8080;
const HOST = '0.0.0.0';
const FETCH_TIMEOUT_MS = 15_000;
const USER_AGENT =
  'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 ' +
  '(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36';

const app = Fastify({ logger: true, bodyLimit: 20 * 1024 * 1024 });

/**
 * Download the raw HTML for a URL with a realistic UA, a 15s timeout, and
 * redirect following. Throws on network/HTTP errors.
 */
async function fetchHtml(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  try {
    const res = await fetch(url, {
      redirect: 'follow',
      signal: controller.signal,
      headers: {
        'User-Agent': USER_AGENT,
        Accept:
          'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.9',
      },
    });
    if (!res.ok) {
      throw new Error(`upstream responded ${res.status} ${res.statusText}`);
    }
    return await res.text();
  } finally {
    clearTimeout(timer);
  }
}

/** Resolve a possibly-relative URL against a base. Returns null if unusable. */
function resolveUrl(raw, base) {
  if (!raw) return null;
  const value = String(raw).trim();
  if (!value) return null;
  // Skip inline data URIs and javascript pseudo-URLs.
  if (/^(data:|javascript:|about:|blob:)/i.test(value)) return null;
  try {
    return new URL(value, base || undefined).href;
  } catch {
    return null;
  }
}

/** Parse a dimension attribute (e.g. "1200", "1200px") into a number or null. */
function parseDimension(value) {
  if (value == null) return null;
  const n = parseInt(String(value).replace(/[^0-9]/g, ''), 10);
  return Number.isFinite(n) && n > 0 ? n : null;
}

/** Tracking pixels / spacers are usually 1x1 (or tiny). Skip them. */
function isTinyPixel(width, height) {
  if (width != null && width <= 2) return true;
  if (height != null && height <= 2) return true;
  return false;
}

/** Decide media kind for an iframe based on its src host. */
function iframeKind(src) {
  if (!src) return 'embed';
  if (
    /(?:youtube\.com|youtu\.be|youtube-nocookie\.com|player\.vimeo\.com|dailymotion\.com|\.mp4(?:$|\?))/i.test(
      src,
    )
  ) {
    return 'video';
  }
  return 'embed';
}

/**
 * Extract images + iframes from a parsed document plus the lead image, return a
 * deduped media[] array conforming to the contract.
 */
function extractMedia(document, baseUrl, leadImage) {
  const byUrl = new Map();
  const media = [];

  const push = (item) => {
    if (!item.url) return;
    const existing = byUrl.get(item.url);
    if (existing) {
      // Enrich an already-seen entry with any richer fields (caption/dims).
      existing.caption = existing.caption ?? item.caption ?? null;
      existing.width = existing.width ?? item.width ?? null;
      existing.height = existing.height ?? item.height ?? null;
      return;
    }
    byUrl.set(item.url, item);
    media.push(item);
  };

  // Lead image first so it wins ordering.
  const lead = resolveUrl(leadImage, baseUrl);
  if (lead) {
    push({ url: lead, kind: 'image', caption: null, width: null, height: null });
  }

  const imgs = document.querySelectorAll ? document.querySelectorAll('img') : [];
  for (const img of imgs) {
    const rawSrc =
      img.getAttribute('src') ||
      img.getAttribute('data-src') ||
      img.getAttribute('data-original') ||
      // Take the first candidate from a srcset if no plain src.
      (img.getAttribute('srcset') || '').split(',')[0]?.trim().split(/\s+/)[0];
    const url = resolveUrl(rawSrc, baseUrl);
    if (!url) continue;
    const width = parseDimension(img.getAttribute('width'));
    const height = parseDimension(img.getAttribute('height'));
    if (isTinyPixel(width, height)) continue;
    const caption =
      img.getAttribute('alt') || img.getAttribute('title') || null;
    push({ url, kind: 'image', caption: caption || null, width, height });
  }

  const iframes = document.querySelectorAll
    ? document.querySelectorAll('iframe')
    : [];
  for (const frame of iframes) {
    const rawSrc =
      frame.getAttribute('src') || frame.getAttribute('data-src');
    const url = resolveUrl(rawSrc, baseUrl);
    if (!url) continue;
    const width = parseDimension(frame.getAttribute('width'));
    const height = parseDimension(frame.getAttribute('height'));
    const caption =
      frame.getAttribute('title') || frame.getAttribute('aria-label') || null;
    push({
      url,
      kind: iframeKind(url),
      caption: caption || null,
      width,
      height,
    });
  }

  return media;
}

/** Normalize Defuddle's varying field names into the contract shape. */
function toResponse(result, url, document) {
  // resolveUrl() returns null for data:/blob: URIs, dropping junk favicons.
  const rawImage = result.image ?? null;
  const image = resolveUrl(rawImage, url);
  const favicon = resolveUrl(result.favicon ?? null, url);
  return {
    url,
    title: result.title || null,
    author: result.author || null,
    // Defuddle returns "" for a missing date; normalize empties to null.
    published: result.published || null,
    description: result.description || null,
    site: result.site || null,
    domain: result.domain ?? null,
    // defuddle/node may expose `lang` or `language` depending on version.
    lang: result.lang ?? result.language ?? null,
    image: image,
    favicon: favicon,
    content: result.content ?? null,
    wordCount: result.wordCount ?? null,
    schemaOrgData: result.schemaOrgData ?? null,
    media: extractMedia(document, url, rawImage),
  };
}

app.get('/health', async () => ({ status: 'ok' }));

app.post('/extract', async (request, reply) => {
  const body = request.body || {};
  const url = typeof body.url === 'string' ? body.url.trim() : '';
  let html = typeof body.html === 'string' ? body.html : null;

  if (!html && !url) {
    return reply
      .code(422)
      .send({ error: 'could not extract', detail: 'provide `url` or `html`' });
  }

  try {
    if (!html) {
      html = await fetchHtml(url);
    }
  } catch (err) {
    return reply.code(422).send({
      error: 'could not extract',
      detail: `failed to fetch url: ${err?.message || String(err)}`,
    });
  }

  try {
    // A URL is required for relative-link resolution; fall back to a base.
    const baseUrl = url || 'https://example.invalid/';
    // defuddle/node (>=0.6) builds its own JSDOM internally and expects an HTML
    // string (or a JSDOM instance) — NOT a linkedom document. We parse the HTML
    // separately with linkedom only to harvest the media[] list.
    const { document } = parseHTML(html);
    const result = await Defuddle(html, baseUrl, { markdown: true });
    return reply.code(200).send(toResponse(result, url || baseUrl, document));
  } catch (err) {
    request.log.error({ err }, 'extraction failed');
    return reply.code(422).send({
      error: 'could not extract',
      detail: err?.message || String(err),
    });
  }
});

// Never let an unexpected error crash the process.
process.on('unhandledRejection', (reason) => {
  app.log.error({ reason }, 'unhandledRejection');
});
process.on('uncaughtException', (err) => {
  app.log.error({ err }, 'uncaughtException');
});

try {
  await app.listen({ port: PORT, host: HOST });
} catch (err) {
  app.log.error(err);
  process.exit(1);
}
