"""Retriever agent: sub-questions -> source store with stable IDs.

The writer may only cite IDs that exist in this store. No ID, no claim."""
from app.config import settings
from app.models import Source
from app.scoring import score_source
from app.search import SearchProvider


def retrieve(search: SearchProvider, sub_questions: list[str], max_sources: int | None = None) -> list[Source]:
    sources: list[Source] = []
    seen_urls: set[str] = set()
    for sub in sub_questions:
        for hit in search.search(sub, max_sources or settings.max_sources_per_question):
            url = hit.get("url", "")
            if not url or url in seen_urls or not hit.get("content"):
                continue
            seen_urls.add(url)
            title = hit.get("title", url)
            score, label, kind = score_source(url, title)
            sources.append(
                Source(
                    id=f"S{len(sources) + 1}",
                    title=title,
                    url=url,
                    content=hit["content"],
                    sub_question=sub,
                    quality_score=score,
                    quality_label=label,
                    quality_kind=kind,
                    source_type=hit.get("source_type", "web"),
                )
            )
    return sources
