import io
import zipfile

import pytest

from core.document_uploads import EmptyFile, PartOfALaw, UnknownLaw, UploadFacts, check_body, check_description, is_law_kind
from schemas.documents import DocumentDescription, DocumentKind, ObtainedHow
from shared.schemas import LawKind, SavedLaw
from shared.utils.law_zip import MANIFEST_NAME, ZipRefused

pytestmark = pytest.mark.unit

_OCDID = "ocd-jurisdiction/country:us/state:me/place:bar_harbor/government"
_CHARTER = SavedLaw(id="charter-1", jurisdiction_ocdid=_OCDID, kind=LawKind.CHARTER, url="https://library.municode.com/me/bar_harbor")
_PART = SavedLaw(
    id="part-1",
    jurisdiction_ocdid=_OCDID,
    kind=LawKind.CHARTER,
    url="https://library.municode.com/me/bar_harbor/part-1",
    part_of_law_id="charter-1",
)
_NO_FACTS = UploadFacts(law=None, part_at_copy_url=None)
_MANIFEST = (
    b'{"entries": [{"paths": ["30-A/1.htm"], "source_url": "https://legislature.maine.gov/statutes/30-A/1.htm",'
    b' "title": "Title 30-A", "chapter": "1", "heading": "Counties", "form_of_government": true,'
    b' "form_of_government_quote": "The county commissioners shall be elected."}]}'
)


def _description(law_id: str | None = None, copy_of_url: str | None = None) -> DocumentDescription:
    return DocumentDescription(
        title="Bar Harbor charter", kind=DocumentKind.CHARTER, obtained_how=ObtainedHow.DOWNLOADED, law_id=law_id, copy_of_url=copy_of_url
    )


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return buffer.getvalue()


def test_a_whole_law_of_the_place_or_no_law_passes():
    check_description(_OCDID, _description(law_id=_CHARTER.id), UploadFacts(law=_CHARTER, part_at_copy_url=None))
    check_description(_OCDID, _description(), _NO_FACTS)


def test_a_law_the_place_lacks_is_refused():
    with pytest.raises(UnknownLaw, match="No law charter-9"):
        check_description(_OCDID, _description(law_id="charter-9"), _NO_FACTS)


def test_a_part_named_as_the_law_or_a_copy_of_a_parts_url_is_refused():
    with pytest.raises(PartOfALaw, match="part of law charter-1"):
        check_description(_OCDID, _description(law_id=_PART.id), UploadFacts(law=_PART, part_at_copy_url=None))
    with pytest.raises(PartOfALaw, match="send that law's whole text"):
        check_description(_OCDID, _description(copy_of_url=_PART.url), UploadFacts(law=None, part_at_copy_url=_PART))


def test_an_empty_file_is_refused():
    with pytest.raises(EmptyFile):
        check_body(DocumentKind.ROSTER, b"")


def test_a_statutes_zip_with_a_good_manifest_passes_and_a_bad_one_is_refused():
    check_body(DocumentKind.STATUTE, _zip({MANIFEST_NAME: _MANIFEST, "30-A/1.htm": b"<html></html>"}))

    with pytest.raises(ZipRefused, match="lacks: 30-A/1.htm"):
        check_body(DocumentKind.STATUTE, _zip({MANIFEST_NAME: _MANIFEST}))


def test_a_statutes_true_mark_without_its_quote_is_refused_naming_the_chapter():
    unquoted = _MANIFEST.replace(b', "form_of_government_quote": "The county commissioners shall be elected."', b"")

    with pytest.raises(ZipRefused, match="Title 30-A, chapter 1: form_of_government is true without"):
        check_body(DocumentKind.STATUTE, _zip({MANIFEST_NAME: unquoted, "30-A/1.htm": b"<html></html>"}))


def test_a_zip_of_pages_on_any_other_law_kind_is_refused():
    with pytest.raises(ZipRefused, match="Only a statute"):
        check_body(DocumentKind.CHARTER, _zip({MANIFEST_NAME: _MANIFEST, "30-A/1.htm": b"<html></html>"}))


def test_a_damaged_zip_on_another_law_kind_is_refused_as_not_opening():
    with pytest.raises(ZipRefused, match="doesn't open"):
        check_body(DocumentKind.CHARTER, b"PK\x03\x04 a damaged Word file")


def test_a_general_document_may_be_any_zip_and_one_file_or_a_word_file_is_never_checked_as_a_zip():
    check_body(DocumentKind.MINUTES, _zip({"minutes/2026-01.pdf": b"%PDF-1.4"}))
    check_body(DocumentKind.STATUTE, b"%PDF-1.4 the whole title")
    check_body(DocumentKind.CHARTER, _zip({"word/document.xml": b"<w:document/>"}))


def test_every_law_kind_is_a_document_kind_and_only_those_are_law_kinds():
    law_kinds = [kind for kind in DocumentKind if is_law_kind(kind)]

    assert [kind.value for kind in law_kinds] == [kind.value for kind in LawKind]
