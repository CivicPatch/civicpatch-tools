"""Recreate pipeline_outcomes from pipeline_runs and pipeline_run_issues.

    cd ~/CivicPatch/cp-infrastructure && mise run prod-backfill < <this file>            # dry
    cd ~/CivicPatch/cp-infrastructure && mise run prod-backfill -- --apply < <this file>

Dry by default: rebuilds inside a transaction, reports the row count and rolls back. `--apply` commits.

Run once after migration 286, which creates the table empty, and again whenever the table is suspected
of drifting from the run history: the rebuild recomputes every pair, so a rerun is safe.
"""

import argparse
import asyncio
import sys

sys.path.insert(0, "/app/src")

from database.database import get_pool  # noqa: E402
from database.pipeline_outcome_refresh import rebuild_pipeline_outcomes  # noqa: E402


async def main(*, apply: bool) -> None:
    pool = await get_pool()
    async with pool.connection() as conn, conn.cursor() as cur:
        written = await rebuild_pipeline_outcomes(cur)
        if apply:
            await conn.commit()
        else:
            await conn.rollback()
    action = "wrote" if apply else "would write"
    print(f"{action} {written} pipeline outcomes")
    if not apply:
        print("Dry run. Re-run with --apply to write.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(apply=args.apply))
