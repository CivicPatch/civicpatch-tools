import asyncio
from typing import Awaitable, Callable, List, Sequence, TypeVar

T = TypeVar("T")

PROVIDER_CONCURRENCY = 4


async def gather_capped(tasks: Sequence[Callable[[], Awaitable[T]]], limit: int = PROVIDER_CONCURRENCY) -> List[T | BaseException]:
    semaphore = asyncio.Semaphore(limit)

    async def run(thunk: Callable[[], Awaitable[T]]) -> T:
        async with semaphore:
            return await thunk()

    return await asyncio.gather(*(run(task) for task in tasks), return_exceptions=True)


def results_or_raise(results: Sequence[T | BaseException]) -> List[T]:
    kept: List[T] = []
    for result in results:
        if isinstance(result, BaseException):
            raise result
        kept.append(result)
    return kept
