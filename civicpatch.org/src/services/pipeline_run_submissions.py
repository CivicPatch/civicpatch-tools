"""What a collector run sends when it ends: its context and its model calls, in one zip. The calls are
recorded, and a pipeline 1 run's law versions; the run's issue is filed by `core.pipeline_run_issues`."""

import json
import logging
import shutil
import zipfile

from core.law_versions import versions_read
from core.pipeline_run_issues import run_issue
from database.issues import upsert_issue
from database.law_issues import supersede_earlier_law_issues
from database.law_versions import record_law_versions_read
from database.llm_calls import record_calls
from shared.utils.statuses import PipelineRunKind

logger = logging.getLogger(__name__)

CONTEXT_FILE = "context.json"
COSTS_FILE = "costs.json"


async def handle_pipeline_run_submission(kind: PipelineRunKind, pipeline_run_id: str, zip_path: str, temp_dir: str) -> None:
    """A background task: a failure is logged, and the run's status, already sent, stands."""
    try:
        with zipfile.ZipFile(zip_path) as zipf:
            context = json.loads(zipf.read(CONTEXT_FILE))
            costs = json.loads(zipf.read(COSTS_FILE))
        law_version_ids = versions_read(kind, context)
        if law_version_ids:
            await record_law_versions_read(pipeline_run_id, law_version_ids)
        recorded = await record_calls(pipeline_run_id, costs["llm_costs"])
        logger.info(f"[{pipeline_run_id}] Recorded {recorded} LLM call(s)")
        issue = run_issue(kind, context)
        if issue is not None:
            await upsert_issue(pipeline_run_id, issue)
        if kind == PipelineRunKind.GOVERNING_LAW_COLLECTOR:
            await supersede_earlier_law_issues(pipeline_run_id)
    except Exception:
        logger.exception(f"[{pipeline_run_id}] {kind} submission failed")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
