# Extractor sidecar

Node + Fastify service wrapping [Defuddle](https://github.com/kepano/defuddle).
Turns a messy news URL (or raw HTML) into clean Markdown + metadata + a media
list. The Python pipeline calls it over HTTP.

## Run

```bash
cd extractor
npm install
node src/server.js          # listens on 0.0.0.0:8080 (override with PORT)
```

Or with Docker:

```bash
docker build -t news-extractor .
docker run -p 8080:8080 news-extractor
```

## API

### `GET /health`

```json
{ "status": "ok" }
```

### `POST /extract`

Body is either `{ "url": "https://..." }` or
`{ "html": "<...>", "url": "https://..." }`. When only `url` is given the server
fetches the HTML itself (realistic User-Agent, 15s timeout, follows redirects).

```bash
# From a live URL
curl -s -X POST http://localhost:8080/extract \
  -H 'content-type: application/json' \
  -d '{"url":"https://www.bbc.com/news/articles/c0000000000o"}' | jq

# From inline HTML
curl -s -X POST http://localhost:8080/extract \
  -H 'content-type: application/json' \
  -d '{"url":"https://example.com/a","html":"<html><head><title>Hi</title></head><body><article><h1>Hi</h1><p>Body text here.</p><img src=\"/p.jpg\" alt=\"a photo\"></article></body></html>"}' | jq
```

Successful response (`200`):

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
  "content": "# markdown content ...",
  "wordCount": 812,
  "schemaOrgData": {},
  "media": [
    { "url": "https://example.com/p1.jpg", "kind": "image", "caption": "alt text", "width": 1200, "height": 800 }
  ]
}
```

On failure the server returns `422 { "error": "could not extract", "detail": "..." }`.

## Notes

- `media[]` items are `{ url, kind, caption, width, height }` with
  `kind ∈ image | video | embed`. Images come from `<img>` (incl. `data-src` /
  first `srcset` candidate) and the lead image; `<iframe>`s become `embed`
  (or `video` for YouTube/Vimeo/etc.). Relative URLs are resolved against the
  page URL, results are deduped, and `data:`/tiny tracking pixels are skipped.
- Built on `defuddle/node` + `linkedom` with `{ markdown: true }`.
