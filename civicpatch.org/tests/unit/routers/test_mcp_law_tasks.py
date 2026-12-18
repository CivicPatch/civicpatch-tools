from unittest.mock import AsyncMock, patch

import mcp
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from core.law_tasks import CollectStatuteTask, FindLawTask, FixStatuteTask, TaskPlace, WaitTask, DoneTask
from routers import mcp as mcp_router
from routers import mcp_law_tasks

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]

_STATE = TaskPlace(jurisdiction_ocdid="ocd-jurisdiction/country:us/state:nh/government", name="New Hampshire")


async def test_every_tool_a_task_names_is_on_the_server():
    async with mcp.Client(mcp_router.build_server("https://civicpatch.example")) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}

    for task in (WaitTask, CollectStatuteTask, FixStatuteTask, FindLawTask, DoneTask):
        assert set(task.model_fields["tools"].default) <= tools


async def test_a_task_answers_with_its_kind_and_steps():
    task = CollectStatuteTask(state=_STATE)
    with patch.object(mcp_law_tasks.law_tasks_service, "get_next_law_task", AsyncMock(return_value=task)):
        answer = await mcp_law_tasks.get_next_law_task("nh")

    assert answer["kind"] == "collect_statute"
    assert answer["steps"] == list(task.steps)


async def test_an_unknown_state_is_an_error_the_agent_can_read():
    unknown = mcp_law_tasks.laws_service.UnknownJurisdiction("ocd-jurisdiction/country:us/state:zq/government")
    with patch.object(mcp_law_tasks.law_tasks_service, "get_next_law_task", AsyncMock(side_effect=unknown)):
        with pytest.raises(ToolError, match="No state zq"):
            await mcp_law_tasks.get_next_law_task("zq")
