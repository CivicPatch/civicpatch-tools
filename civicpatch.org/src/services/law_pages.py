import database.jurisdictions as jurisdictions_db
import database.law_versions as law_versions_db
import database.laws as laws_db
import lib.cache as cache
import services.law_versions as law_versions_service
from core.law_pages import law_page, part_href, part_page, unlinked
from schemas.law_pages import LawPage, PageLink, PartRedirect, RenderedText
from services.blog_sync import render_post_html, sanitize_html
from shared.schemas import LawVersion, SavedLaw

# Invariant: a stored text never changes, so its rendering is cached under its blob.
_CACHE_PREFIX = "law_text"


class UnknownLaw(Exception):
    pass


async def get_law_page(law_id: str) -> LawPage | PartRedirect:
    law = await laws_db.get_law_by_id(law_id)
    if law is None or law.part_of_law_id is not None:
        raise UnknownLaw(law_id)
    parts = await laws_db.get_parts([law.id])
    if parts:
        return PartRedirect(href=part_href(law.id, parts[0].id))
    version = await law_versions_db.get_newest_law_version(law.id)
    return law_page(law, await _jurisdiction_link(law), version, await _text(version))


async def get_part_page(law_id: str, part_id: str) -> LawPage:
    law = await laws_db.get_law_by_id(law_id)
    if law is None or law.part_of_law_id is not None:
        raise UnknownLaw(law_id)
    parts = await laws_db.get_parts([law.id])
    part = next((each for each in parts if each.id == part_id), None)
    if part is None:
        raise UnknownLaw(part_id)
    version = await law_versions_db.get_newest_law_version(part.id)
    return part_page(law, await _jurisdiction_link(law), parts, part, version, await _text(version))


async def _jurisdiction_link(law: SavedLaw) -> PageLink:
    name = await jurisdictions_db.get_active_jurisdiction_name(law.jurisdiction_ocdid)
    if name is None:
        raise UnknownLaw(law.id)
    return PageLink(label=name, href=f"/{law.jurisdiction_ocdid}")


async def _text(version: LawVersion | None) -> RenderedText | None:
    if version is None:
        return None
    key = f"{_CACHE_PREFIX}:{version.text_blob_id}"
    cached = await cache.get_cached(key)
    if cached is not None:
        return RenderedText.model_validate(cached)
    try:
        found = await law_versions_service.read_law_version(version.id)
    except law_versions_service.LawVersionNotFound:
        # Constraint: nonprod buckets expire objects while their rows stay.
        return None
    body, toc = render_post_html(unlinked(found.text))
    # Invariant: Markdown builds the headings' list with ElementTree, which escapes their words, so it needs no cleaning.
    text = RenderedText(body_html=sanitize_html(body), toc_html=toc)
    await cache.set_cached(key, text.model_dump())
    return text
