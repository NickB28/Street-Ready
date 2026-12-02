from typing import Generic, Iterator, TypeVar

K = TypeVar("K")
V = TypeVar("V")

INITIAL_CAPACITY = 8


class HashMap(Generic[K, V]):
    def __init__(self) -> None:
        self._buckets: list[list[tuple[K, V]]] = [[] for _ in range(INITIAL_CAPACITY)]
        self._size = 0

    @property
    def capacity(self) -> int:
        return len(self._buckets)

    def __len__(self) -> int:
        return self._size

    def _bucket_for(self, key: K) -> list[tuple[K, V]]:
        index = hash(key) %self.capacity
        return self._buckets[index]

    def put(self, key: K, value: V) -> None:
        bucket = self._bucket_for(key)
        for position, (existing, _) in enumerate(bucket):
            if existing == key:
                bucket[position] = (key, value)
                return
        if (self._size + 1) / self.capacity > 0.75:
            self._resize()
            bucket = self._bucket_for(key)
        bucket.append((key, value))
        self._size += 1

    def get(self, key: K, default: V | None = None) -> V | None:
        bucket = self._bucket_for(key)
        for existing, value in bucket:
            if existing == key:
                return value
        return default
    
    def delete(self, key: K) -> bool:
        bucket = self._bucket_for(key)
        for position, (existing, _) in enumerate(bucket):
            if existing == key:
                del bucket[position]
                self._size -= 1
                return True
        return False

    def __contains__(self, key: object) -> bool:
        bucket = self._bucket_for(key)  # type: ignore[arg-type]
        return any(existing == key for existing, _ in bucket)

    def __iter__(self) -> Iterator[K]:
        for bucket in self._buckets:
            for key, _ in bucket:
                yield key
    @property
    def load_factor(self) -> float:
        return self._size / self.capacity

    def _resize(self) -> None:
        old_buckets = self._buckets
        self._buckets = [[] for _ in range(len(old_buckets) * 2)]
        for bucket in old_buckets:
            for key, value in bucket:
                self._bucket_for(key).append((key, value))
            