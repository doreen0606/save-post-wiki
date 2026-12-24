"""Open the note saved for a post in the default Markdown app."""
import json
import subprocess
import sys
from pathlib import Path


def open_note(post_file):
    """The title comes from the saved web page."""
    post = json.loads(Path(post_file).read_text(encoding="utf-8"))
    folder = Path("notes").resolve()
    path = (folder / f"{post['title']}.md").resolve()
    if path.parent != folder:
        raise SystemExit("The note title is not a valid file name.")
    subprocess.run(["open", str(path)], check=True)


if __name__ == "__main__":
    open_note(sys.argv[1])
