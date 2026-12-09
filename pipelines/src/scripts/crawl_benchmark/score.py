"""How well a strategy's picks match a law's true parts."""

from typing import List

from pydantic import BaseModel, ConfigDict


class Score(BaseModel):
    model_config = ConfigDict(frozen=True)

    true_parts: int
    found: int
    # Picked but not a part: each one a wasted fetch.
    extra: int

    @property
    def recall(self) -> float:
        return self.found / self.true_parts if self.true_parts else 1.0


def normalized(url: str) -> str:
    return url.strip().rstrip("/")


def score(picked: List[str], truth: List[str]) -> Score:
    true_parts = {normalized(url) for url in truth}
    found = 0
    extra = 0
    for url in {normalized(url) for url in picked}:
        if url in true_parts:
            found += 1
        else:
            extra += 1
    return Score(true_parts=len(true_parts), found=found, extra=extra)
