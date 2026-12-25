"""CLI progress on stderr, shared by collection and editorial workers."""
import logging
import threading
from contextlib import contextmanager

from scripts.i18n import Labels, listing, tr
from scripts.ui import live, paint

progress = logging.getLogger("savepostwiki.progress")
LABELS = Labels({"classify": "分類", "write": "寫筆記", "synthesize": "主題整合", "grade": "評分"})


class LiveHandler(logging.Handler):
    """Print progress lines above the rows of requests still running."""

    def emit(self, record):
        live.print(self.format(record))


def enable_progress():
    if not progress.handlers:
        progress.addHandler(LiveHandler())
    progress.propagate = False
    progress.setLevel(logging.INFO)


def model_activity(role, model, payload):
    if role == "classify":
        subject = tr('{0} 則貼文', len(payload['sources']))
    else:
        # One worker owns a topic; synthesis names it directly, while the
        # writer and grader carry it on each item in their request.
        topics = [payload["topic"]] if role == "synthesize" else [
            item["topic"] for item in payload["topics" if role == "grade" else "sections"]
        ]
        subject = listing((tr('〈{topic}〉', topic=topic) for topic in dict.fromkeys(topics)))
    return f"{LABELS[role]}  {subject}  {paint(model, 'dim', live.stream)}"


@contextmanager
def model_wait(role, model, payload):
    """Show one live row per running request; without a terminal, one line when it starts."""
    if not progress.isEnabledFor(logging.INFO):
        yield
        return
    activity = model_activity(role, model, payload)
    key = threading.get_ident()
    if live.animated:
        live.start(key, activity)
    else:
        progress.info("→ %s", activity)
    try:
        yield
    finally:
        live.stop(key)


def heading(title):
    """Separate the steps of one command, in the same stream as the progress lines."""
    progress.info("\n%s", paint(f"━━ {title} ━━", "title", live.stream))


def done(text):
    progress.info("%s %s", paint("✓", "green", live.stream), text)


def warn(text):
    progress.info("%s %s", paint("!", "yellow", live.stream), text)
