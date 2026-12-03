import pytest

from runners.pipeline01_governing_law_collector.charter_publishers import (
    ICC,
    MUNICODE,
    PUBLISHERS,
    directory_url,
    icc_entries,
    missing_exports,
    municode_entries,
)

pytestmark = pytest.mark.unit

DIRECTORY = """
<div class="state OR"><a class="codeLink" href="https://ecode360.com/AL4334">City of Albany</a>
  <a class="codeLink" href="https://clatsopcounty.municipal.codes">Clatsop County</a></div>
<div class="state NY"><a class="codeLink" href="https://ecode360.com/AL0001">City of Albany</a></div>
"""


def test_a_states_icc_entries_are_its_own_div_only():
    assert [entry.url for entry in icc_entries(DIRECTORY, "or")] == ["https://ecode360.com/AL4334", "https://clatsopcounty.municipal.codes"]


def test_municode_entries_read_the_saved_client_list():
    clients = '[{"ClientID": 1, "ClientName": "Oregon City", "Url": "https://library.municode.com/or/oregon_city"}]'

    assert [(entry.name, entry.url) for entry in municode_entries(clients, "or")] == [("Oregon City", "https://library.municode.com/or/oregon_city")]


def test_a_directory_url_names_the_state_where_the_publisher_needs_it():
    assert directory_url(MUNICODE, "or") == "https://api.municode.com/Clients/stateAbbr?stateAbbr=OR"
    assert directory_url(ICC, "or") == ICC.url


def test_a_publisher_refusing_agents_is_asked_for_until_saved():
    assert missing_exports(PUBLISHERS, {"local.yml"}) == [MUNICODE]
    assert missing_exports(PUBLISHERS, {"local.yml", "municode.json"}) == []
