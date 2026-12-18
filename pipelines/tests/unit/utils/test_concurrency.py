import asyncio

import pytest

from utils.concurrency import gather_capped, results_or_raise

pytestmark = pytest.mark.unit


@pytest.mark.asyncio
async def test_tasks_overlap_up_to_the_limit_and_answer_in_their_order():
    running = 0
    most = 0

    async def task(number: int) -> int:
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.01 * (5 - number % 5))
        running -= 1
        return number

    results = await gather_capped([lambda number=number: task(number) for number in range(10)], limit=4)

    assert results == list(range(10))
    assert most == 4


def test_the_first_exception_in_order_is_raised_and_otherwise_the_results_kept():
    first = ValueError("first")

    with pytest.raises(ValueError, match="first"):
        results_or_raise([1, first, RuntimeError("second")])
    assert results_or_raise([1, 2]) == [1, 2]
