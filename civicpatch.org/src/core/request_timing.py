REQUEST_EVENT = "request"


def request_log_line(method: str, route: str, status: int, duration_ms: int) -> str:
    """Route templates and methods hold no spaces, so logfmt needs no quoting."""
    fields = {"method": method, "route": route, "status": status, "duration_ms": duration_ms}
    return REQUEST_EVENT + " " + " ".join(f"{key}={value}" for key, value in fields.items())


def server_timing_header(duration_ms: int) -> str:
    return f"app;dur={duration_ms}"
