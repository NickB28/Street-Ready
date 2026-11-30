from typing import Generic, Iterator, TypeVar

K = TypeVar("K")
V = TypeVar("V")

INITIAL_CAPACITY = 8


class HashMap(Generic[K, V]):
    def __init__(self) -> None:
        self._buckets = [[] for _ in range(INITIAL_CAPACITY)]
        self._size = 0

    @property
    def capacity(self) -> int:
        return len(self._buckets)

    def __len__(self) -> int:
        return self._size