"""Run a command with keys read from Infisical at run time, when your own mise config names an Infisical
(INFISICAL_PROJECT_ID, INFISICAL_DOMAIN); without one, the command runs as it is. Standard library only: it runs
before setup has. Values are never printed or written to disk.

    python3 scripts/infisical_env.py -- <cmd...>    the dev stack's keys: /apps/pipelines and /apps/civicpatch
"""
import os
import subprocess
import sys

INFISICAL_ENV_KEYS = ("INFISICAL_PROJECT_ID", "INFISICAL_DOMAIN")
INFISICAL_ENV = "dev"
PIPELINES_PATH = "/apps/pipelines"
CIVICPATCH_PATH = "/apps/civicpatch"
DEV_STACK_PATHS = (PIPELINES_PATH, CIVICPATCH_PATH)
# Set inside a wrapped command, so a command that calls this again doesn't wrap itself twice.
FROM_INFISICAL = "CP_SECRETS_FROM_INFISICAL"
USAGE_EXIT = 2


def infisical_command(env: dict[str, str], paths: tuple[str, ...], inner: list[str]) -> list[str] | None:
    """`inner` inside one `infisical run` per folder; None when no Infisical is named."""
    project_id, domain = (env.get(key, "") for key in INFISICAL_ENV_KEYS)
    if not (project_id and domain):
        return None
    command = list(inner)
    for path in reversed(paths):
        command = ["infisical", "run", "--silent", f"--projectId={project_id}", f"--domain={domain}",
                   f"--env={INFISICAL_ENV}", f"--path={path}", "--", *command]
    return command


def run_with_infisical(env: dict[str, str], paths: tuple[str, ...], inner: list[str]) -> subprocess.CompletedProcess | None:
    """None when no Infisical is named or its CLI isn't installed."""
    command = infisical_command(env, paths, inner)
    if command is None:
        return None
    try:
        return subprocess.run(command, env={**env, FROM_INFISICAL: "1"})
    except FileNotFoundError:
        return None


def main(argv: list[str]) -> int:
    inner = argv[1:] if argv[:1] == ["--"] else argv
    if not inner:
        print(__doc__, file=sys.stderr)
        return USAGE_EXIT
    env = dict(os.environ)
    if not env.get(FROM_INFISICAL):
        result = run_with_infisical(env, DEV_STACK_PATHS, inner)
        if result is not None:
            return result.returncode
    os.execvp(inner[0], inner)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
