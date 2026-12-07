import pytest

from lib.person_field_labels import read_person_field_labels

pytestmark = pytest.mark.unit


def test_the_labels_are_the_ones_the_editor_bundles():
    labels = read_person_field_labels()

    assert labels["end_date"] == "Term end"
    assert labels["emails"] == "Email"
