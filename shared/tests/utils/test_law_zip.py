import io
import json
import zipfile

import pytest

from shared.utils.file_limits import MAX_FILE_BYTES, MAX_PARTS
from shared.utils.law_zip import MANIFEST_NAME, ZipRefused, is_law_zip, read_manifest

_CHAPTER_24 = "II/24/24-mrg.htm"
_CHAPTER_41 = "III/41/41-mrg.htm"
_PAGE = b"<html><body>RSA 41:1 Selectmen.</body></html>"


def _entry(paths: list[str], url: str, mark: bool = True) -> dict:
    return {
        "paths": paths,
        "source_url": url,
        "title": "Title III: Towns, Cities, Village Districts",
        "chapter": "41",
        "heading": "Selectmen in Towns",
        "form_of_government": mark,
    }


_GOOD_MANIFEST = {
    "entries": [
        _entry([_CHAPTER_24], "https://gc.nh.gov/rsa/html/II/24/24-mrg.htm"),
        _entry([_CHAPTER_41], "https://www.gc.nh.gov/rsa/html/III/41/41-mrg.htm", mark=False),
    ]
}


def _zip(files: dict[str, bytes], manifest: dict | None = _GOOD_MANIFEST, compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=compression) as archive:
        if manifest is not None:
            archive.writestr(MANIFEST_NAME, json.dumps(manifest))
        for name, body in files.items():
            archive.writestr(name, body)
    return buffer.getvalue()


_GOOD_FILES = {_CHAPTER_24: _PAGE, _CHAPTER_41: _PAGE}


def _refusal(body: bytes) -> str:
    with pytest.raises(ZipRefused) as refused:
        read_manifest(body)
    return str(refused.value)


def test_a_good_zip_gives_its_entries_in_order_with_their_marks():
    manifest = read_manifest(_zip(_GOOD_FILES))

    assert [(entry.paths, entry.form_of_government) for entry in manifest.entries] == [
        ((_CHAPTER_24,), True),
        ((_CHAPTER_41,), False),
    ]


def test_a_chapter_of_several_section_pages_is_one_entry():
    sections = ["ca/gov/34000.html", "ca/gov/34001.html"]
    manifest = {"entries": [_entry(sections, "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml")]}

    [entry] = read_manifest(_zip({path: _PAGE for path in sections}, manifest)).entries

    assert entry.paths == tuple(sections)


def test_a_zip_with_a_word_file_inside_is_not_a_law_zip_and_other_bodies_are_not_zips():
    word = _zip({"word/document.xml": b"<w:document/>"}, manifest=None)

    assert (is_law_zip(word), is_law_zip(_PAGE), is_law_zip(b"%PDF-1.4")) == (False, False, False)
    assert is_law_zip(_zip(_GOOD_FILES)) is True


def test_a_zip_that_does_not_open_is_refused_as_such():
    broken = b"PK\x03\x04 not really a zip"

    assert is_law_zip(broken) is True
    assert "doesn't open" in _refusal(broken)


def test_a_zip_without_a_manifest_is_refused():
    assert f"No {MANIFEST_NAME}" in _refusal(_zip(_GOOD_FILES, manifest=None))


def test_a_manifest_that_does_not_parse_is_refused():
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        archive.writestr(MANIFEST_NAME, "{not json")
    assert "doesn't fit its schema" in _refusal(body.getvalue())


def test_an_entry_without_its_mark_is_refused():
    unmarked = _entry([_CHAPTER_24], "https://gc.nh.gov/rsa/html/II/24/24-mrg.htm")
    del unmarked["form_of_government"]

    assert "form_of_government" in _refusal(_zip({_CHAPTER_24: _PAGE}, {"entries": [unmarked]}))


def test_an_unknown_field_is_refused_rather_than_dropped():
    misspelt = _entry([_CHAPTER_24], "https://gc.nh.gov/rsa/html/II/24/24-mrg.htm")
    misspelt["form_of_goverment"] = True

    assert "form_of_goverment" in _refusal(_zip({_CHAPTER_24: _PAGE}, {"entries": [misspelt]}))


def test_a_manifest_naming_a_file_the_zip_lacks_is_refused_with_its_name():
    assert f"lacks: {_CHAPTER_41}" in _refusal(_zip({_CHAPTER_24: _PAGE}))


def test_a_file_the_manifest_leaves_out_is_refused_with_its_name():
    assert "leaves out files in the zip: III/31/31-mrg.htm" in _refusal(_zip({**_GOOD_FILES, "III/31/31-mrg.htm": _PAGE}))


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("/etc/41.htm", "absolute path"),
        ("../41.htm", "climbs out"),
        ("III\\41.htm", "backslash"),
        ("III/41.docx", "not an HTML or PDF file"),
    ],
)
def test_an_unsafe_or_other_kind_of_file_in_the_zip_is_refused(path: str, reason: str):
    assert reason in _refusal(_zip({**_GOOD_FILES, path: _PAGE}))


def test_an_unsafe_path_in_the_manifest_is_refused():
    manifest = {"entries": [_entry(["../41.htm"], "https://gc.nh.gov/rsa/html/III/41/41-mrg.htm")]}

    assert "climbs out" in _refusal(_zip({}, manifest))


def test_a_compression_read_whole_is_refused():
    assert "stored or deflate" in _refusal(_zip(_GOOD_FILES, compression=zipfile.ZIP_BZIP2))


def test_a_zip_that_unpacks_past_the_cap_is_refused():
    big = b" " * (MAX_FILE_BYTES + 1)

    assert "past the cap" in _refusal(_zip({_CHAPTER_24: big, _CHAPTER_41: _PAGE}))


def test_entries_past_the_parts_cap_are_refused():
    paths = [f"III/{number}.htm" for number in range(MAX_PARTS + 1)]
    entries = [_entry([path], f"https://gc.nh.gov/rsa/{path}") for path in paths]

    assert "entries" in _refusal(_zip({path: _PAGE for path in paths}, {"entries": entries}))


def test_entries_on_two_hosts_are_refused():
    manifest = {
        "entries": [
            _entry([_CHAPTER_24], "https://gc.nh.gov/rsa/html/II/24/24-mrg.htm"),
            _entry([_CHAPTER_41], "https://law.justia.com/codes/new-hampshire/title-iii/chapter-41/"),
        ]
    }

    assert "another host" in _refusal(_zip(_GOOD_FILES, manifest))


def test_a_file_or_url_listed_twice_is_refused():
    url = "https://gc.nh.gov/rsa/html/II/24/24-mrg.htm"
    same_url = {"entries": [_entry([_CHAPTER_24], url), _entry([_CHAPTER_41], url)]}
    same_file = {
        "entries": [
            _entry([_CHAPTER_24], url),
            _entry([_CHAPTER_24], "https://gc.nh.gov/rsa/html/III/41/41-mrg.htm"),
        ]
    }

    assert "listed twice" in _refusal(_zip(_GOOD_FILES, same_url))
    assert "listed twice" in _refusal(_zip({_CHAPTER_24: _PAGE}, same_file))


def test_a_name_in_the_zip_twice_is_refused():
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as archive:
        archive.writestr(MANIFEST_NAME, json.dumps(_GOOD_MANIFEST))
        for name, page in _GOOD_FILES.items():
            archive.writestr(name, page)
        archive.writestr(_CHAPTER_41, b"<html>another 41</html>")

    assert "in the zip twice" in _refusal(body.getvalue())
