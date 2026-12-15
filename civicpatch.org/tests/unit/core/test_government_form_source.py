"""Who a saved government form is recorded as set by."""

import pytest

from core.government_form_source import FormSourceRefused, form_quote, recorded_form_source
from shared.schemas import PersonFormSource, QuoteScope, RunFormSource, Source, SourceExtras

pytestmark = pytest.mark.unit

_RUN = RunFormSource(
    pipeline_run_id="run-1",
    quote=Source(url="https://example.gov/charter", note="a mayor", extras=SourceExtras(law_version_id="v-1", matched_in=QuoteScope.SENTENCE)),
)


def test_a_persons_form_is_recorded_as_theirs():
    assert recorded_form_source(None, "user-1") == PersonFormSource(user_id="user-1")


def test_a_runs_form_is_recorded_with_its_run_and_quote():
    assert recorded_form_source(_RUN, None) == _RUN


def test_a_runs_form_without_its_quote_is_refused():
    with pytest.raises(FormSourceRefused):
        recorded_form_source(None, None)


def test_a_person_claiming_a_runs_source_is_refused():
    with pytest.raises(FormSourceRefused):
        recorded_form_source(_RUN, "user-1")


def test_only_a_runs_form_shows_its_quote():
    assert form_quote(_RUN) == _RUN.quote
    assert form_quote(PersonFormSource(user_id="user-1")) is None
    assert form_quote(None) is None
