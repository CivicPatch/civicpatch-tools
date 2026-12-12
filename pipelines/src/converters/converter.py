"""What every format's reader offers: how its files are labelled, how they open, and how they become markdown."""

from dataclasses import dataclass
from typing import Callable


class Unreadable(Exception):
    """The file is in the reader's format but can't be read."""


@dataclass(frozen=True)
class Converter:
    name: str
    labelled: Callable[[str], bool]
    opens_as: Callable[[bytes], bool]
    to_markdown: Callable[[bytes], str]
