import importlib.util
import sys
from pathlib import Path

import pytest

# The scripts sit in the repo's scripts/, outside any package: loaded by path.
_SCRIPTS = Path(__file__).resolve().parents[4] / "scripts"
sys.path.insert(0, str(_SCRIPTS))
_spec = importlib.util.spec_from_file_location("infisical_env", _SCRIPTS / "infisical_env.py")
infisical_env = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(infisical_env)

pytestmark = pytest.mark.unit

_NAMED = {"INFISICAL_PROJECT_ID": "project-1", "INFISICAL_DOMAIN": "https://infisical.example"}


@pytest.mark.parametrize("env", [{}, {"INFISICAL_PROJECT_ID": "project-1"}])
def test_without_an_infisical_named_the_command_is_not_wrapped(env):
    assert infisical_env.infisical_command(env, infisical_env.DEV_STACK_PATHS, ["docker", "compose", "up"]) is None


def test_the_command_runs_inside_one_infisical_run_per_folder_in_order():
    command = infisical_env.infisical_command(_NAMED, ("/apps/pipelines", "/apps/civicpatch"), ["docker", "compose", "up"])

    flags = ["--silent", "--projectId=project-1", "--domain=https://infisical.example", "--env=dev"]
    assert command == [
        "infisical", "run", *flags, "--path=/apps/pipelines", "--",
        "infisical", "run", *flags, "--path=/apps/civicpatch", "--",
        "docker", "compose", "up",
    ]
