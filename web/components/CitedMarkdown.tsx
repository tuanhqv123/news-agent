"use client";

import * as React from "react";
import { CitationChip } from "./CitationChip";
import type { Citation } from "@/lib/types";

interface CitedMarkdownProps {
  markdown: string;
  citations: Citation[];
}

/**
 * Lightweight markdown renderer with inline citation chips.
 * Supports: ## / ### headings, - / 1. lists, > blockquotes, paragraphs,
 * and inline **bold**, *italic*, `code`, [text](url), and [n] citations.
 * Every [n] is joined to citations[marker===n]; dangling markers are dropped.
 */
export function CitedMarkdown({ markdown, citations }: CitedMarkdownProps) {
  const byMarker = React.useMemo(() => {
    const map = new Map<number, Citation>();
    for (const c of citations) map.set(c.marker, c);
    return map;
  }, [citations]);

  const blocks = React.useMemo(() => parseBlocks(markdown), [markdown]);

  const renderInline = React.useCallback(
    (text: string, keyPrefix: string) =>
      renderInlineWithCitations(text, keyPrefix, byMarker),
    [byMarker]
  );

  return (
    <div className="prose-news">
      {blocks.map((block, i) => {
        const key = `b${i}`;
        switch (block.type) {
          case "h2":
            return <h2 key={key}>{renderInline(block.text, key)}</h2>;
          case "h3":
            return <h3 key={key}>{renderInline(block.text, key)}</h3>;
          case "blockquote":
            return (
              <blockquote key={key}>
                {renderInline(block.text, key)}
              </blockquote>
            );
          case "ul":
            return (
              <ul key={key}>
                {block.items.map((it, j) => (
                  <li key={`${key}-${j}`}>{renderInline(it, `${key}-${j}`)}</li>
                ))}
              </ul>
            );
          case "ol":
            return (
              <ol key={key}>
                {block.items.map((it, j) => (
                  <li key={`${key}-${j}`}>{renderInline(it, `${key}-${j}`)}</li>
                ))}
              </ol>
            );
          default:
            return <p key={key}>{renderInline(block.text, key)}</p>;
        }
      })}
    </div>
  );
}

// ---- Block parsing ----

type Block =
  | { type: "p" | "h2" | "h3" | "blockquote"; text: string }
  | { type: "ul" | "ol"; items: string[] };

function parseBlocks(md: string): Block[] {
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;

  while (i < lines.length) {
    let line = lines[i];

    if (line.trim() === "") {
      i++;
      continue;
    }

    // Headings
    if (/^###\s+/.test(line)) {
      blocks.push({ type: "h3", text: line.replace(/^###\s+/, "") });
      i++;
      continue;
    }
    if (/^##\s+/.test(line)) {
      blocks.push({ type: "h2", text: line.replace(/^##\s+/, "") });
      i++;
      continue;
    }
    if (/^#\s+/.test(line)) {
      blocks.push({ type: "h2", text: line.replace(/^#\s+/, "") });
      i++;
      continue;
    }

    // Blockquote
    if (/^>\s?/.test(line)) {
      const buf: string[] = [];
      while (i < lines.length && /^>\s?/.test(lines[i])) {
        buf.push(lines[i].replace(/^>\s?/, ""));
        i++;
      }
      blocks.push({ type: "blockquote", text: buf.join(" ") });
      continue;
    }

    // Unordered list
    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*]\s+/, ""));
        i++;
      }
      blocks.push({ type: "ul", items });
      continue;
    }

    // Ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ""));
        i++;
      }
      blocks.push({ type: "ol", items });
      continue;
    }

    // Paragraph (collect consecutive non-empty, non-block lines)
    const buf: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !/^#{1,3}\s+/.test(lines[i]) &&
      !/^>\s?/.test(lines[i]) &&
      !/^\s*[-*]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i])
    ) {
      buf.push(lines[i]);
      i++;
    }
    blocks.push({ type: "p", text: buf.join(" ") });
  }

  return blocks;
}

// ---- Inline parsing: citations + basic markdown ----

function renderInlineWithCitations(
  text: string,
  keyPrefix: string,
  byMarker: Map<number, Citation>
): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  // Match runs of consecutive markers like [1] or [2][3] and split on them.
  const re = /(\[\d+\](?:\s*\[\d+\])*)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let k = 0;

  while ((m = re.exec(text)) !== null) {
    if (m.index > last) {
      out.push(
        ...renderText(text.slice(last, m.index), `${keyPrefix}-t${k}`)
      );
    }
    // Extract individual markers within the run.
    const nums = m[1].match(/\d+/g) ?? [];
    for (const n of nums) {
      const marker = parseInt(n, 10);
      const citation = byMarker.get(marker);
      if (!citation) continue; // drop dangling [n]
      out.push(
        <CitationChip
          key={`${keyPrefix}-c${k}-${marker}`}
          citation={citation}
        />
      );
    }
    last = m.index + m[1].length;
    k++;
  }

  if (last < text.length) {
    out.push(...renderText(text.slice(last), `${keyPrefix}-t${k}`));
  }

  return out;
}

/** Render plain markdown inline emphasis without citations. */
function renderText(text: string, keyPrefix: string): React.ReactNode[] {
  // Order matters: links, bold, italic, code.
  const tokens: React.ReactNode[] = [];
  const re =
    /(\[([^\]]+)\]\(([^)]+)\))|(\*\*([^*]+)\*\*)|(\*([^*]+)\*)|(`([^`]+)`)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let k = 0;

  while ((m = re.exec(text)) !== null) {
    if (m.index > last) tokens.push(text.slice(last, m.index));
    if (m[1]) {
      tokens.push(
        <a
          key={`${keyPrefix}-l${k}`}
          href={m[3]}
          target="_blank"
          rel="noopener noreferrer"
        >
          {m[2]}
        </a>
      );
    } else if (m[4]) {
      tokens.push(<strong key={`${keyPrefix}-b${k}`}>{m[5]}</strong>);
    } else if (m[6]) {
      tokens.push(<em key={`${keyPrefix}-i${k}`}>{m[7]}</em>);
    } else if (m[8]) {
      tokens.push(
        <code
          key={`${keyPrefix}-co${k}`}
          className="rounded bg-hover px-1.5 py-0.5 font-mono text-[0.85em] text-fg"
        >
          {m[9]}
        </code>
      );
    }
    last = m.index + m[0].length;
    k++;
  }
  if (last < text.length) tokens.push(text.slice(last));
  return tokens;
}
