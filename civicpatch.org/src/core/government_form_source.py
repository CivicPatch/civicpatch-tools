"""Who a saved government form is recorded as set by: a person, or a run with the quote it read the form
from. A run never replaces a person's."""

from shared.schemas import GovernmentFormSource, PersonFormSource, RunFormSource


class FormSourceRefused(Exception):
    """A run's form without its quote, or a person's body claiming a run's."""


def recorded_form_source(sent: RunFormSource | None, user_id: str | None) -> GovernmentFormSource:
    """`user_id` is None for the service key, which only runs use."""
    if user_id is not None:
        if sent is not None:
            raise FormSourceRefused("a person's form is recorded as theirs: send it without a source")
        return PersonFormSource(user_id=user_id)
    if sent is None:
        raise FormSourceRefused("a run's form is sent with its source: the run and the quote it read it from")
    return sent
