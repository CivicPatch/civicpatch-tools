"""One log line and a Server-Timing header per HTTP request, named by its route template so
Grafana can rank routes without a raw URL's ids splitting them."""

import logging
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from core.request_timing import request_log_line, server_timing_header

logger = logging.getLogger(__name__)

# Only FastAPI routes record a template in scope; static mounts and 404s have none.
NO_ROUTE = "no_route"
# An exception escaping the app becomes a 500 in Starlette's outermost error middleware.
UNHANDLED_STATUS = 500
SERVER_TIMING_HEADER = b"server-timing"
MILLISECONDS_PER_SECOND = 1000


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * MILLISECONDS_PER_SECOND)


def _route_template(scope: Scope) -> str:
    route = scope.get("route")
    if route is None:
        return NO_ROUTE
    return route.path


class RequestTiming:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = UNHANDLED_STATUS

        async def send_with_timing(message: Message) -> None:
            nonlocal status
            if message["type"] != "http.response.start":
                await send(message)
                return
            status = message["status"]
            header = (SERVER_TIMING_HEADER, server_timing_header(_elapsed_ms(started)).encode())
            await send({**message, "headers": [*message.get("headers", []), header]})

        try:
            await self.app(scope, receive, send_with_timing)
        finally:
            logger.info(request_log_line(scope["method"], _route_template(scope), status, _elapsed_ms(started)))
