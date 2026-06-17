"""Cluster recent source documents into Stories — WITHOUT an embedding model.

Pipeline:
  1. SimHash near-duplicate bucketing (Hamming <= threshold).
  2. TF-IDF cosine over (title + lead/excerpt) above a cosine threshold.
     (1) and (2) are unioned into candidate groups (``grouping.group_documents``).
  3. LLM confirmation: for each candidate group with >= 2 docs, ask the pipeline
     LLM whether the headlines describe the SAME specific event; split if not.

Each confirmed group becomes a Story (status=draft) with StorySource rows.
Singletons are valid 1-source stories.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone

from slugify import slugify
from sqlalchemy import select

from newsagent.config import settings
from newsagent.db.models import (
    Category,
    SourceDocument,
    Story,
    StorySource,
    StoryStatus,
    SourceRole,
)
from newsagent.db.session import session_scope
from newsagent.llm import pipeline_llm
from newsagent.observability.scoring import run_config

logger = logging.getLogger(__name__)


def _doc_text(doc: SourceDocument) -> str:
    """Title + lead/excerpt used for TF-IDF and the LLM prompt."""
    parts = [doc.title or "", doc.excerpt or ""]
    if not doc.excerpt and doc.content_markdown:
        # First ~400 chars of body as the "lead".
        parts.append(doc.content_markdown[:400])
    return " ".join(p for p in parts if p).strip()


def cluster_key_for(doc_ids: list[int]) -> str:
    """Stable hash of a set of doc ids (order-independent)."""
    payload = ",".join(str(i) for i in sorted(doc_ids))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:32]


def _unique_slug(db, base: str) -> str:
    base = slugify(base or "story") or "story"
    base = base[:280]
    candidate = base
    suffix = 2
    while db.scalar(select(Story.id).where(Story.slug == candidate)) is not None:
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def _confirm_with_llm(docs: list[SourceDocument]) -> list[list[int]]:
    """Ask the LLM whether the group is one event. Returns subgroups of ids.

    On any failure, falls back to keeping the candidate group intact.
    """
    headlines = [{"id": d.id, "headline": d.title or _doc_text(d)[:160]} for d in docs]
    prompt = (
        "You are grouping news articles by the SAME specific real-world event.\n"
        "Given these headlines, decide which describe the same single event.\n"
        "Headlines (JSON):\n"
        f"{json.dumps(headlines, ensure_ascii=False)}\n\n"
        "Respond with ONLY a JSON object of the form:\n"
        '{"same": true} if ALL headlines are the same event, or\n'
        '{"same": false, "groups": [[id, id], [id]]} partitioning the ids into '
        "same-event subgroups. Use the integer ids exactly as given."
    )
    try:
        spec = pipeline_llm(temperature=0.0)
        client = spec.client()
        resp = client.invoke(prompt, config=run_config("clustering"))
        content = resp.content if hasattr(resp, "content") else str(resp)
        data = _parse_json_object(content)
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM confirmation failed, keeping candidate group: %s", exc)
        return [[d.id for d in docs]]

    if not isinstance(data, dict):
        return [[d.id for d in docs]]
    if data.get("same") is True:
        return [[d.id for d in docs]]

    raw_groups = data.get("groups")
    valid_ids = {d.id for d in docs}
    if isinstance(raw_groups, list) and raw_groups:
        subgroups: list[list[int]] = []
        seen: set[int] = set()
        for g in raw_groups:
            if not isinstance(g, list):
                continue
            members = [int(x) for x in g if isinstance(x, (int, float)) and int(x) in valid_ids]
            members = [m for m in members if m not in seen]
            if members:
                subgroups.append(sorted(members))
                seen.update(members)
        # Any ids the LLM dropped become their own singletons.
        for missing in valid_ids - seen:
            subgroups.append([missing])
        if subgroups:
            return subgroups

    # Could not parse a usable partition: keep intact.
    return [[d.id for d in docs]]


_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _parse_json_object(text: str) -> dict | None:
    from newsagent.llm import strip_reasoning

    text = strip_reasoning(text or "").strip()
    try:
        return json.loads(text)
    except Exception:  # noqa: BLE001
        match = _JSON_RE.search(text)
        if match:
            try:
                return json.loads(match.group(0))
            except Exception:  # noqa: BLE001
                return None
    return None


_CATEGORY_VALUES = {c.value for c in Category}


def _llm_event_groups(
    docs: list[SourceDocument],
) -> tuple[list[list[int]], dict[int, str]]:
    """Ask the LLM to group ALL recent docs by event AND assign each a category.

    This is the primary (semantic) clustering signal — lexical similarity alone
    misses same-event articles that different outlets headline differently. The
    same call also classifies each group's category, which selects the writing
    expert downstream (no extra LLM call).

    Returns ``(groups, id_to_category)``. On failure, returns all-singletons.
    """
    items = [
        {
            "id": d.id,
            "source": (d.source.name if d.source else ""),
            "title": d.title or "",
            "lead": (d.excerpt or (d.content_markdown or ""))[:160],
        }
        for d in docs
    ]
    cats = ", ".join(sorted(_CATEGORY_VALUES))
    prompt = (
        "You are a news desk editor grouping articles that cover the SAME specific "
        "real-world event/story (as in Perplexity Discover's 'N sources').\n"
        "Most articles cover DISTINCT events and must each be their own group. Only "
        "group articles that report the same single event (e.g. the same election "
        "result, product launch, match, ruling, or incident), even if outlets word "
        "the headline differently. Also assign each group ONE category.\n\n"
        f"Allowed categories: {cats}\n\n"
        "Articles (JSON):\n"
        f"{json.dumps(items, ensure_ascii=False)}\n\n"
        'Respond with ONLY a JSON object: {"groups": [{"ids": [id, ...], '
        '"category": "<one allowed category>"}, ...]} partitioning EVERY id into '
        "same-event groups. Use the integer ids exactly."
    )
    valid_ids = {d.id for d in docs}
    try:
        spec = pipeline_llm(temperature=0.0)
        resp = spec.client().invoke(prompt, config=run_config("clustering"))
        content = resp.content if hasattr(resp, "content") else str(resp)
        data = _parse_json_object(content)
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM event grouping failed, using singletons: %s", exc)
        return [[i] for i in valid_ids], {}

    groups: list[list[int]] = []
    id_to_category: dict[int, str] = {}
    seen: set[int] = set()
    raw = (data or {}).get("groups") if isinstance(data, dict) else None
    if isinstance(raw, list):
        for g in raw:
            # Tolerate both {"ids":[...],"category":...} and a bare [id,...] list.
            if isinstance(g, dict):
                ids_raw, cat = g.get("ids"), g.get("category")
            elif isinstance(g, list):
                ids_raw, cat = g, None
            else:
                continue
            if not isinstance(ids_raw, list):
                continue
            members = [
                int(x)
                for x in ids_raw
                if isinstance(x, (int, float)) and int(x) in valid_ids and int(x) not in seen
            ]
            if not members:
                continue
            groups.append(members)
            seen.update(members)
            if cat in _CATEGORY_VALUES:
                for m in members:
                    id_to_category[m] = cat
    # Any ids the LLM dropped become singletons.
    for missing in valid_ids - seen:
        groups.append([missing])
    return (groups or [[i] for i in valid_ids]), id_to_category


def _merge_simhash_dups(
    groups: list[list[int]], by_id: dict[int, SourceDocument], max_hamming: int
) -> list[list[int]]:
    """Union groups whose docs are SimHash near-duplicates (safety net for exact
    re-publications the LLM might split)."""
    from newsagent.cluster.simhash import hamming_distance

    parent = {i: i for g in groups for i in g}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    for g in groups:
        for i in g:
            union(i, g[0])

    ids = list(parent)
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            da, dbb = by_id[ids[a]], by_id[ids[b]]
            if da.simhash is not None and dbb.simhash is not None:
                if hamming_distance(da.simhash, dbb.simhash) <= max_hamming:
                    union(ids[a], ids[b])

    merged: dict[int, list[int]] = {}
    for i in ids:
        merged.setdefault(find(i), []).append(i)
    return list(merged.values())


def _majority_category(group: list[int], id_to_category: dict[int, str]) -> str:
    """Pick the most common LLM-assigned category in a group (default tech_science)."""
    from collections import Counter

    votes = Counter(id_to_category[i] for i in group if i in id_to_category)
    if not votes:
        return Category.tech_science.value
    return votes.most_common(1)[0][0]


def _create_story(db, docs: list[SourceDocument], category: str) -> int:
    """Create a Story + StorySource rows for a confirmed group of docs."""
    # Primary = highest trust_weight, tie-break earliest published/fetched.
    def _sort_key(d: SourceDocument):
        trust = d.source.trust_weight if d.source else 1.0
        ts = d.published_at or d.fetched_at
        # Higher trust first (negate), then earlier timestamp first.
        return (-(trust or 0.0), ts or datetime.max.replace(tzinfo=timezone.utc))

    ordered = sorted(docs, key=_sort_key)
    primary = ordered[0]

    slug = _unique_slug(db, primary.title or f"story-{primary.id}")
    try:
        category_enum = Category(category)
    except ValueError:
        category_enum = Category.tech_science
    story = Story(
        slug=slug,
        status=StoryStatus.draft,
        category=category_enum,
        cluster_key=cluster_key_for([d.id for d in docs]),
        source_count=len(docs),
    )
    db.add(story)
    db.flush()  # assign story.id

    for d in ordered:
        role = SourceRole.primary if d.id == primary.id else SourceRole.supporting
        db.add(
            StorySource(
                story_id=story.id,
                source_document_id=d.id,
                role=role,
            )
        )
    return story.id


def cluster_recent() -> list[int]:
    """Group unclustered recent source_documents into Stories.

    Returns the list of newly-created Story ids (status=draft, no Post yet).
    """
    cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.cluster_window_hours)
    new_story_ids: list[int] = []

    with session_scope() as db:
        already_clustered = select(StorySource.source_document_id)
        rows = db.scalars(
            select(SourceDocument)
            .where(SourceDocument.fetched_at >= cutoff)
            .where(SourceDocument.id.notin_(already_clustered))
        ).all()

        if not rows:
            return []

        by_id = {d.id: d for d in rows}

        # Primary signal: LLM groups all recent docs by event AND assigns category.
        llm_groups, id_to_category = _llm_event_groups(rows)
        # Safety net: union exact SimHash near-duplicates the LLM may have split.
        confirmed_groups = _merge_simhash_dups(
            llm_groups, by_id, settings.cluster_simhash_max_hamming
        )
        multi = sum(1 for g in confirmed_groups if len(g) > 1)
        logger.info(
            "clustering: %d docs -> %d stories (%d multi-source)",
            len(rows),
            len(confirmed_groups),
            multi,
        )

        for group in confirmed_groups:
            docs = [by_id[i] for i in group if i in by_id]
            if not docs:
                continue
            category = _majority_category(group, id_to_category)
            try:
                story_id = _create_story(db, docs, category)
                new_story_ids.append(story_id)
            except Exception as exc:  # noqa: BLE001
                logger.warning("failed creating story for docs %s: %s", group, exc)

    return new_story_ids
