from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import services.law_tasks as law_tasks_service
import services.laws as laws_service
from core.law_tasks import GET_NEXT_LAW_TASK, LawTask
from pydantic import TypeAdapter

_TASK_ADAPTER: TypeAdapter[LawTask] = TypeAdapter(LawTask)


def add_law_task_tools(server: MCPServer) -> None:
    server.add_tool(
        get_next_law_task,
        name=GET_NEXT_LAW_TASK,
        description=(
            "The next task in collecting a state's laws (two letters, \"nh\"): its kind, its place, what a run missed, "
            "and the steps and tools to do it. Do its steps in order, then call this again; stop at done."
        ),
    )


async def get_next_law_task(state: str) -> dict:
    try:
        task = await law_tasks_service.get_next_law_task(state)
    except laws_service.UnknownJurisdiction as error:
        raise ToolError(f"No state {state}: {error}") from error
    return _TASK_ADAPTER.dump_python(task, mode="json")
