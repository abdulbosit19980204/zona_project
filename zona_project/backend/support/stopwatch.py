"""Bitta savol ichidagi bosqichlar vaqti (AN10): decide'ning qaysi qismi sekin — semantik qidiruv, AI, PRBC jonli karta, baza
qidiruvi. runner.process_question yig'adi, Message.timing ga «d_<nom>» (ms) bo'lib yoziladi. Oqimga bog'liq (thread-local)."""
import functools
import threading
import time
from contextlib import contextmanager

_LOCAL = threading.local()


@contextmanager
def collect():
    prev = getattr(_LOCAL, "data", None)
    _LOCAL.data = data = {}
    try:
        yield data
    finally:
        _LOCAL.data = prev


def add(name, ms):
    data = getattr(_LOCAL, "data", None)
    if data is not None:
        data[name] = data.get(name, 0) + int(ms)


def timed(name):
    def deco(fn):
        @functools.wraps(fn)
        def inner(*a, **k):
            if getattr(_LOCAL, "data", None) is None:
                return fn(*a, **k)
            t = time.monotonic()
            try:
                return fn(*a, **k)
            finally:
                add(name, (time.monotonic() - t) * 1000)
        return inner
    return deco
