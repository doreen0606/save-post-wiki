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


def model_activity(role, model, payload):
    labels = {
        "classify": "分類收藏用途與主題",
        "learn": "撰寫學習類段落",
        "inspire": "撰寫靈感類段落",
        "synthesize": "統整主題摘要",
        "grade": "評估草稿品質",
    }
    if role == "classify":
        subject = f"{len(payload['sources'])} 筆來源"
    else:
        # One worker owns a topic; synthesis names it directly, while the
        # writer and grader carry it on each item in their request.
        topics = [payload["topic"]] if role == "synthesize" else [
            item["topic"] for item in payload["topics" if role == "grade" else "sections"]
        ]
        subject = "、".join(f"〈{topic}〉" for topic in dict.fromkeys(topics))
    return f"{labels[role]}｜{subject}｜{model}"


@contextmanager
def model_wait(role, model, payload):
    if not progress.isEnabledFor(logging.INFO):
        yield
        return

    start = time.monotonic()
    done = Event()
    activity = model_activity(role, model, payload)
    progress.info("→ %s", activity)

    def heartbeat():
        while not done.wait(10):
            progress.info("… %s｜已等候 %d 秒", activity, time.monotonic() - start)

    timer = Thread(target=heartbeat, daemon=True)
    timer.start()
    try:
        yield
    finally:
        done.set()
        timer.join()
