from database.database import get_pool
from schemas.required_laws import RequiredLaw

_COLUMNS = "required_laws.state, required_laws.lsad, required_laws.kind, required_laws.citation"


def _rule(row: tuple) -> RequiredLaw:
    return RequiredLaw(state=row[0], lsad=row[1], kind=row[2], citation=row[3])


async def get_required_laws(state: str) -> list[RequiredLaw]:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(
            f"SELECT {_COLUMNS} FROM required_laws WHERE required_laws.state = %s "
            "ORDER BY required_laws.lsad, required_laws.kind",
            (state,),
        )
        rows = await cur.fetchall()
    return [_rule(row) for row in rows]


async def save_required_laws(rules: list[RequiredLaw], user_id: str) -> None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        for rule in rules:
            await cur.execute(
                """INSERT INTO required_laws (state, lsad, kind, citation, added_by_user_id)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (state, lsad, kind) DO UPDATE SET citation = EXCLUDED.citation""",
                (rule.state, rule.lsad, rule.kind.value, rule.citation, user_id),
            )
        await conn.commit()
