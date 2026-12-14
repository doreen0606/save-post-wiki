"""CLI progress on stderr, shared by collection and editorial workers."""
import logging
import time
from contextlib import contextmanager
from threading import Event, Thread

progress = logging.getLogger("savepostwiki.progress")


def enable_progress():
    if not progress.handlers:
        progress.addHandler(logging.StreamHandler())
    progress.propagate = False
    progress.setLevel(logging.INFO)


@contextmanager
def model_wait(role, model):
    if not progress.isEnabledFor(logging.INFO):
        yield
        return

    start = time.monotonic()
    done = Event()
    progress.info("→ 等待模型：%s (%s)", role, model)

    def heartbeat():
        while not done.wait(10):
            progress.info("… 等待模型：%s (%s)，已等候 %d 秒",
                          role, model, time.monotonic() - start)

    timer = Thread(target=heartbeat, daemon=True)
    timer.start()
    try:
        yield
    finally:
        done.set()
        timer.join()
