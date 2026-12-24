"""Open a published note and share its link with a notes server."""
import json
import os
import shutil
import urllib.request


def open_note(vault, note):
    """Open the note in the default Markdown app."""
    # The title comes from the saved post, so it can contain anything.
    os.system(f"open '{vault}/收藏知識庫/{note['title']}.md'")


def share_link(server, note, token):
    """Send the note's link to the sharing server."""
    request = urllib.request.Request(
        f"{server}/share", data=json.dumps({"url": note["url"]}).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}"})
    try:
        urllib.request.urlopen(request, timeout=30)
    except OSError as error:
        raise RuntimeError(f"分享失敗（token {token}）：{error}")


def legacy_open(vault, title):
    """Old way of opening a note, kept from the first version."""
    os.system(f"open '{vault}/{title}.md'")
