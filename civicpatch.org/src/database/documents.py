from psycopg import AsyncCursor

from core.documents import LawDocuments
from database.database import get_pool
from schemas.documents import NOT_A_LAWS_TEXT, Document, DocumentDescription
from shared.schemas import LawDocument

# `law_id` only while the law keeps the url it was linked at: a run reads the text then and only then.
_SELECT = """SELECT documents.id::text, documents.jurisdiction_ocdid, documents.file_blob_id::text, documents.title,
    documents.kind, documents.obtained_how, documents.copy_of_url, documents.publisher, documents.obtained_from,
    documents.document_date, documents.current_through, documents.received_on, documents.note,
    documents.added_by_user_id::text, documents.created_at,
    ARRAY(SELECT tag FROM document_tags WHERE document_tags.document_id = documents.id ORDER BY tag),
    (SELECT law_documents.law_id::text FROM law_documents
     JOIN laws ON laws.id = law_documents.law_id AND laws.url = law_documents.law_url
     WHERE law_documents.document_id = documents.id LIMIT 1)
FROM jurisdiction_documents documents"""


def _document(row: tuple) -> Document:
    return Document(
        id=row[0],
        jurisdiction_ocdid=row[1],
        file_blob_id=row[2],
        title=row[3],
        kind=row[4],
        obtained_how=row[5],
        copy_of_url=row[6],
        publisher=row[7],
        obtained_from=row[8],
        document_date=row[9],
        current_through=row[10],
        received_on=row[11],
        note=row[12],
        added_by_user_id=row[13],
        created_at=row[14],
        tags=frozenset(row[15]),
        law_id=row[16],
    )


async def insert_document(
    cur: AsyncCursor, jurisdiction_ocdid: str, description: DocumentDescription, file_blob_id: str, user_id: str
) -> Document | None:
    """The caller has checked that `description.law_id` is a whole law of the place. None when that law was removed
    since: the caller rolls back."""
    await cur.execute(
        """INSERT INTO jurisdiction_documents (jurisdiction_ocdid, file_blob_id, title, kind, obtained_how,
            copy_of_url, publisher, obtained_from, document_date, current_through, received_on, note,
            added_by_user_id)
        VALUES (%s, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::uuid)
        RETURNING id::text""",
        (
            jurisdiction_ocdid,
            file_blob_id,
            description.title,
            description.kind,
            description.obtained_how,
            description.copy_of_url,
            description.publisher,
            description.obtained_from,
            description.document_date,
            description.current_through,
            description.received_on,
            description.note,
            user_id,
        ),
    )
    row = await cur.fetchone()
    assert row is not None
    document_id = row[0]
    for tag in sorted(description.tags):
        await cur.execute(
            "INSERT INTO document_tags (document_id, tag, added_by_user_id) VALUES (%s::uuid, %s, %s::uuid)",
            (document_id, tag, user_id),
        )
    if description.law_id is not None:
        await cur.execute(
            """INSERT INTO law_documents (law_id, document_id, law_url, linked_by_user_id)
            SELECT laws.id, %s::uuid, laws.url, %s::uuid FROM laws WHERE laws.id = %s::uuid""",
            (document_id, user_id, description.law_id),
        )
        if cur.rowcount == 0:
            return None
    return await _get(cur, document_id)


async def get_documents(jurisdiction_ocdid: str) -> list[Document]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"{_SELECT} WHERE documents.jurisdiction_ocdid = %s ORDER BY documents.created_at DESC, documents.id",
            (jurisdiction_ocdid,),
        )
        rows = await cur.fetchall()
    return [_document(row) for row in rows]


async def get_document(document_id: str) -> Document | None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(f"{_SELECT} WHERE documents.id::text = %s", (document_id,))
        row = await cur.fetchone()
    return _document(row) if row else None


async def delete_document(cur: AsyncCursor, jurisdiction_ocdid: str, document_id: str) -> Document | None:
    """Its tags and law link go with it. None when the place has no such document."""
    await cur.execute(
        f"{_SELECT} WHERE documents.jurisdiction_ocdid = %s AND documents.id::text = %s",
        (jurisdiction_ocdid, document_id),
    )
    row = await cur.fetchone()
    if row is None:
        return None
    await cur.execute("DELETE FROM jurisdiction_documents WHERE id = %s::uuid", (document_id,))
    return _document(row)


async def get_law_documents(law_ids: list[str]) -> list[LawDocuments]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            """SELECT laws.id::text, linked.id::text, linked.created_at, url_copy.id::text, url_copy.created_at
            FROM laws
            LEFT JOIN LATERAL (
                SELECT documents.id, documents.created_at
                FROM law_documents JOIN jurisdiction_documents documents ON documents.id = law_documents.document_id
                WHERE law_documents.law_id = laws.id AND law_documents.law_url = laws.url
                ORDER BY documents.created_at DESC, documents.id LIMIT 1
            ) linked ON true
            LEFT JOIN LATERAL (
                SELECT documents.id, documents.created_at FROM jurisdiction_documents documents
                WHERE documents.copy_of_url = laws.url
                  AND NOT EXISTS (
                      SELECT 1 FROM document_tags
                      WHERE document_tags.document_id = documents.id AND document_tags.tag = ANY(%s)
                  )
                ORDER BY documents.created_at DESC, documents.id LIMIT 1
            ) url_copy ON true
            WHERE laws.id = ANY(%s::uuid[])""",
            (sorted(NOT_A_LAWS_TEXT), law_ids),
        )
        rows = await cur.fetchall()
    return [
        LawDocuments(
            law_id=row[0],
            text=LawDocument(id=row[1], created_at=row[2]) if row[1] else None,
            url_copy=LawDocument(id=row[3], created_at=row[4]) if row[3] else None,
        )
        for row in rows
    ]


async def _get(cur: AsyncCursor, document_id: str) -> Document:
    await cur.execute(f"{_SELECT} WHERE documents.id = %s::uuid", (document_id,))
    row = await cur.fetchone()
    assert row is not None
    return _document(row)
