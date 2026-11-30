"""Tiny thread-safe memory cache so unchanged work is not repeated."""

from __future__ import annotations

from collections import OrderedDict
from functools import wraps
from threading import Lock
from typing import Any, Callable, TypeVar

F = TypeVar("F", bound=Callable[..., Any])


def freeze(value: Any) -> Any:
    """Turn lists, dicts and sets into a hashable cache key."""
    if isinstance(value, dict):
        return ("dict", tuple((freeze(k), freeze(v)) for k, v in value.items()))
    if isinstance(value, (list, tuple)):
        return ("seq", tuple(freeze(v) for v in value))
    if isinstance(value, (set, frozenset)):
        return ("set", frozenset(freeze(v) for v in value))
    # The type is part of the key because 1, 1.0 and True compare as equal.
    return (type(value), value)


def memoize(maxsize: int = 128) -> Callable[[F], F]:
    """Least-recently-used cache that also accepts list and dict arguments.

    Callers must treat the returned object as read-only.
    """

    def decorate(function: F) -> F:
        store: OrderedDict[Any, Any] = OrderedDict()
        lock = Lock()

        @wraps(function)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            key = (freeze(args), freeze(kwargs))
            with lock:
                if key in store:
                    store.move_to_end(key)
                    return store[key]
            result = function(*args, **kwargs)
            with lock:
                store[key] = result
                store.move_to_end(key)
                while len(store) > maxsize:
                    store.popitem(last=False)
            return result

        return wrapper  # type: ignore[return-value]

    return decorate
