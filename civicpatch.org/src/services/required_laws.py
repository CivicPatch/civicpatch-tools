import database.required_laws as required_laws_db
from schemas.required_laws import RequiredLaw


async def get_required_laws(state: str) -> list[RequiredLaw]:
    return await required_laws_db.get_required_laws(state)


async def save_required_laws(rules: list[RequiredLaw], user_id: str) -> list[RequiredLaw]:
    await required_laws_db.save_required_laws(rules, user_id)
    states: list[str] = []
    for rule in rules:
        if rule.state not in states:
            states.append(rule.state)
    saved: list[RequiredLaw] = []
    for state in states:
        saved.extend(await required_laws_db.get_required_laws(state))
    return saved
