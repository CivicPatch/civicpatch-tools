"""The jurisdiction tools: its fields as the jurisdiction GET gives them, the PATCH's body, its laws, a place or a
state at a time, and its documents, each through the route's own service."""

from typing import Annotated

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field, ValidationError

import database.jurisdictions as jurisdictions_db
import environment
import services.extras_organizations as extras_organizations_service
import services.government_form as government_form_service
import services.jurisdiction_extras as jurisdiction_extras_service
import services.documents as documents_service
import services.law_tasks as law_tasks_service
import services.laws as laws_service
import services.required_laws as required_laws_service
from core.document_uploads import PartOfALaw, UnknownLaw
from core.government_form_source import FormSourceRefused
from core.page_urls import upload_link_url
from database.blocked_downloads import LISTED_ISSUE_TYPES
from routers.api.documents import UNKNOWN_CONTENT_TYPE, UPLOAD_TOKEN_HEADER
from routers.api.pipeline_runs import DISPATCH_MODE
from routers.mcp_caller import maintainer_id
from schemas.pagination import paginated_response, pagination_offset
from schemas.documents import MAX_UPLOAD_LINKS, DocumentKind, DocumentToUpload
from schemas.laws import MAX_SAVES, LawSave
from schemas.required_laws import MAX_RULES, RequiredLaw
from shared.schemas import JurisdictionExtras
from shared.utils.file_limits import MAX_FILE_BYTES, MAX_PARTS
from shared.utils.law_zip import MANIFEST_NAME, LawZipManifest
from shared.utils.law_zip_check import check_manifest

BYTES_PER_MB = 1024 * 1024
LAW_ZIP_STEPS = (
    "Check a law's {manifest} before you zip and upload it: send the file's text. A law too long for one page is "
    "sent as a zip of its parts' pages; today that is a state's statute, whose parts are its chapters, as the "
    "steps say. It answers every problem at once, or, with none, the chapter count, the marked count, the "
    "chapters by title and each marked chapter with its quote. Fix and check again until it has no problems. "
    "The steps, in order: "
    "1. Find the titles whose chapters set the form of local government: the offices of counties, cities and towns, "
    "their councils and boards, and how each is chosen. Download each of those chapters' text, and any chapter that "
    "comes with them at no extra cost. Take a page holding a whole chapter where the publisher has one, never only "
    "index pages. Every page from one host. Leave out a chapter repealed whole. "
    "2. A page you can't get (refused, challenged, not found): leave it out, never work around it, and name it to "
    "the user with its url. "
    "3. Search each chapter's own text, never only its title or heading, for those offices and how each is chosen "
    "(elected, appointed, by district). Mark a chapter form_of_government true only with "
    "form_of_government_quote: a sentence from its text that sets an office or how it is chosen, copied word for "
    "word. Every other chapter is false, with no quote. At least one is true. "
    "4. Write {manifest}: {{\"entries\": [...]}}, one entry per chapter in the code's own order, at most "
    "{max_parts}: paths (the chapter's files in the zip, in reading order, each .html, .htm or .pdf), source_url (the "
    "page it came from, each once), title (\"Title 5: Counties\"), chapter (\"31\"), heading (\"County "
    "Officers\"), form_of_government and form_of_government_quote. Every file in the zip is in one entry. "
    "5. Call this tool with it; fix every problem it names. "
    "6. Show the user how many chapters, the ones left out, and each true chapter with its quote, and wait for a yes. "
    "7. Zip the files with {manifest} at the top, with deflate, at most {max_mb} MB unpacked. Then call "
    "start_uploads with one document on the law's place: its kind (statute), law_id the law's id, copy_of_url its link, "
    "and run its script at once. A refused zip says why: fix it and call again. "
    "8. When the run ends, list_blocked_downloads for the place lists any chapter not read: fix or drop it and send "
    "the zip again."
).format(manifest=MANIFEST_NAME, max_parts=MAX_PARTS, max_mb=MAX_FILE_BYTES // BYTES_PER_MB)

# One page of blocked downloads is one batch the person approves.
BLOCKED_DOWNLOADS_PAGE_SIZE = MAX_UPLOAD_LINKS

# Raised as a ToolError so the agent reads why; the SDK hides any other exception's message.
AGENT_REFUSALS = (
    ValidationError,
    PermissionError,
    *jurisdiction_extras_service.UNKNOWN_JURISDICTION,
    government_form_service.GovernmentFormNotAtLevel,
    government_form_service.SetByPerson,
    FormSourceRefused,
    extras_organizations_service.UnknownRole,
    laws_service.UnknownJurisdiction,
    laws_service.UnknownLaw,
    laws_service.DuplicateLaw,
    laws_service.SavedTwice,
    documents_service.UnknownJurisdiction,
    UnknownLaw,
    PartOfALaw,
    documents_service.NoDocument,
)


def add_jurisdiction_tools(server: MCPServer) -> None:
    server.add_tool(
        get_jurisdiction,
        description="A jurisdiction's own fields: government form, organizations, and its laws under `laws`.",
    )
    server.add_tool(
        update_jurisdiction,
        description=(
            "Set a jurisdiction's fields, the same as PATCH /api/v1/jurisdictions/{ocdid}: send only the fields to "
            "change. A field sent replaces what is there: read it with get_jurisdiction first and send the whole "
            "value. Returns the jurisdiction's fields as saved."
        ),
    )
    server.add_tool(
        get_laws,
        description=(
            "Every law saved for a state's jurisdictions (two letters, \"ca\"), each with its place, kind, link, name, "
            "citation and id. Call it before saving a state's laws, to see which places and kinds are already set."
        ),
    )
    server.add_tool(
        save_laws,
        description=(
            "Set laws, one place or a whole state's in one call: each is a place's law of one kind, given by the link "
            "to its table of contents (the page that lists its parts: a code's front page on its publisher, a "
            "charter's contents, a place's ballot measures page), never a chapter or section. A place has one law per "
            "kind: saving its kind again replaces the link there. Add name and citation where the page states them, "
            "and source_url when you found the link on another page. A place's kind twice in one call refuses the "
            "whole call, nothing saved. Each place saved starts its pipeline 1 run unless one is in flight; the state's starts "
            "from its statute's upload. Answers with every law added, changed (before and after) and unchanged, and "
            "pipeline_run_ids for the runs started. "
            "Try every link yourself. For any you can't get (refused, challenged, not found, unreadable), tell the "
            "user what failed and exactly how to resolve it, then save what they give you. Never work around a refusal."
        ),
    )
    server.add_tool(
        get_required_laws,
        description=(
            "The kinds of law a state's places must have (two letters, \"nh\"), each by the legal status word the "
            "place's name ends in and the law that requires it. Pipeline 1 files an issue for a place with none of that kind saved."
        ),
    )
    server.add_tool(
        save_required_laws,
        description=(
            "Set kinds of law a state's places must have: state, lsad (the legal status word the "
            "place's name ends in, \"city\"), kind, and citation, the state law that requires it (\"RSA 49-B:2\"). Save one only "
            "when you have read that law and it requires every such place to have it; a law that lets places adopt "
            "one is no requirement. Saving a rule again replaces its citation. Answers each state's rules."
        ),
    )
    server.add_tool(
        list_blocked_downloads,
        description=(
            f"Places in a state (two letters, \"me\") where a pipeline was refused, challenged or kept out by "
            "robots.txt, or where governing_law_collector found no law it needs, "
            f"{BLOCKED_DOWNLOADS_PAGE_SIZE} a page by name: which pipeline (`pipeline_kind`: "
            "governing_law_collector reads laws, people_collector the roster), the urls that kept it out (`blocked`), "
            "those read that failed or were not the law saved (`not_read`, a link to correct), each kind of law the place must have and has none of (`missing_kinds`), since "
            "when and for how many runs (`failing`), and the place's laws with the ids start_uploads takes. Open each "
            "listed url first; search only when it isn't what the pipeline needs."
        ),
    )
    server.add_tool(
        start_uploads,
        description=(
            f"One-time links to send up to {MAX_UPLOAD_LINKS} files to a place's documents: a PDF, a scanned PDF, a "
            ".docx or a saved page. Describe each: title, kind, obtained_how, and every other field the file or its "
            "source states. copy_of_url is the url the file is a copy of; leave it out for a file never on the web. "
            "law_id when the file is the whole text of one of the place's laws, never a chapter. Pipeline 1 reads a "
            "law's text, or a copy of a law's url, in place of the web until it is removed. A state's statute is a zip "
            f"of its chapters' pages with {MANIFEST_NAME} at its top, shaped as the answer's manifest_schema; any "
            "other law is one file. Before calling it, show "
            "the person the batch (place, title, file) and wait for one yes. Run `script` from a shell that holds the "
            "files, each `<file for link ...>` replaced by its file's path; every link works once and expires at "
            "`expires_at`. Never show a token anywhere else. Any document refused means no links are made: fix or "
            "drop it and call again."
        ),
    )
    server.add_tool(check_law_manifest, description=LAW_ZIP_STEPS)
    server.add_tool(
        list_documents,
        description="A place's documents, newest first, with their ids remove_document takes. Maintainers only.",
    )
    server.add_tool(
        remove_document,
        description="Remove one of a place's documents. A law it was the text of reads the web again. Returns the place's documents.",
    )
    server.add_tool(
        remove_law,
        description="Remove one law and its parts, named by its id in get_jurisdiction's or get_laws' `laws`. Returns the place's laws.",
    )


async def get_jurisdiction(jurisdiction_ocdid: str) -> dict:
    if await jurisdictions_db.get_jurisdiction(jurisdiction_ocdid) is None:
        raise ToolError(f"No such jurisdiction: {jurisdiction_ocdid}")
    details = await government_form_service.jurisdiction_details_fields(jurisdiction_ocdid)
    return details.model_dump(mode="json")


async def update_jurisdiction(jurisdiction_ocdid: str, extras: JurisdictionExtras, ctx: Context) -> dict:
    try:
        await jurisdiction_extras_service.save_jurisdiction_extras(jurisdiction_ocdid, extras, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    details = await government_form_service.jurisdiction_details_fields(jurisdiction_ocdid)
    return details.model_dump(mode="json")


async def get_laws(state: str) -> dict:
    laws = await laws_service.get_state_laws(state)
    return {"laws": [law.model_dump(mode="json") for law in laws]}


async def save_laws(laws: Annotated[list[LawSave], Field(min_length=1, max_length=MAX_SAVES)], ctx: Context) -> dict:
    try:
        answer = await law_tasks_service.save_laws_and_collect(laws, maintainer_id(ctx), DISPATCH_MODE)
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return {**answer.saved.model_dump(mode="json"), "pipeline_run_ids": answer.pipeline_run_ids}


async def remove_law(jurisdiction_ocdid: str, law_id: str, ctx: Context) -> dict:
    try:
        await laws_service.remove_law(jurisdiction_ocdid, law_id, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    laws = await laws_service.get_laws(jurisdiction_ocdid)
    return {"laws": [law.model_dump(mode="json") for law in laws]}


async def get_required_laws(state: str) -> dict:
    rules = await required_laws_service.get_required_laws(state)
    return {"required_laws": [rule.model_dump(mode="json") for rule in rules]}


async def save_required_laws(
    rules: Annotated[list[RequiredLaw], Field(min_length=1, max_length=MAX_RULES)], ctx: Context
) -> dict:
    try:
        saved = await required_laws_service.save_required_laws(rules, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return {"required_laws": [rule.model_dump(mode="json") for rule in saved]}


async def list_blocked_downloads(state: str, page: int = 1) -> dict:
    page = max(page, 1)
    downloads, total = await documents_service.get_blocked_downloads(
        state.lower(), LISTED_ISSUE_TYPES, BLOCKED_DOWNLOADS_PAGE_SIZE, pagination_offset(page, BLOCKED_DOWNLOADS_PAGE_SIZE)
    )
    return paginated_response(
        total, page, BLOCKED_DOWNLOADS_PAGE_SIZE, [download.model_dump(mode="json") for download in downloads]
    )


async def start_uploads(
    documents: Annotated[list[DocumentToUpload], Field(min_length=1, max_length=MAX_UPLOAD_LINKS)], ctx: Context
) -> dict:
    try:
        links = await documents_service.start_uploads(documents, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    instance_url = environment.instance_url()
    commands = [upload_command(upload_link_url(instance_url, link.id), link.token, link.id) for link in links]
    answer: dict = {
        "links": [
            {
                "id": link.id,
                "jurisdiction_ocdid": link.jurisdiction_ocdid,
                "title": link.title,
                "expires_at": link.expires_at.isoformat(),
            }
            for link in links
        ],
        "script": "\n".join(commands),
    }
    if _has_a_statute(documents):
        answer["manifest_schema"] = LawZipManifest.model_json_schema()
    return answer


async def check_law_manifest(manifest: str) -> dict:
    return check_manifest(manifest).model_dump(mode="json")


def _has_a_statute(documents: list[DocumentToUpload]) -> bool:
    for document in documents:
        if document.description.kind == DocumentKind.STATUTE:
            return True
    return False


async def list_documents(jurisdiction_ocdid: str, ctx: Context) -> dict:
    try:
        # Documents are private to maintainers.
        maintainer_id(ctx)
        documents = await documents_service.get_documents(jurisdiction_ocdid)
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    return {"documents": [document.model_dump(mode="json") for document in documents]}


async def remove_document(jurisdiction_ocdid: str, document_id: str, ctx: Context) -> dict:
    try:
        await documents_service.remove_document(jurisdiction_ocdid, document_id, maintainer_id(ctx))
    except AGENT_REFUSALS as error:
        raise ToolError(str(error)) from error
    documents = await documents_service.get_documents(jurisdiction_ocdid)
    return {"documents": [document.model_dump(mode="json") for document in documents]}


def upload_command(upload_url: str, token: str, link_id: str) -> str:
    # curl labels --data-binary as a form unless told; the route stores the label it is sent.
    return (
        f'curl -sS --fail-with-body -X PUT "{upload_url}" -H "{UPLOAD_TOKEN_HEADER}: {token}" '
        f'-H "Content-Type: {UNKNOWN_CONTENT_TYPE}" --data-binary @"<file for link {link_id}>"'
    )
