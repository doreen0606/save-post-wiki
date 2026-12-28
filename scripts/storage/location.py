"""Where the default workspace is: the one saved by `spw setup`, or a folder in the home directory."""
from __future__ import annotations

import os
from pathlib import Path


def workspace_config() -> Path:
    """The file, outside any workspace, that names the default one."""
    return Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'savepostwiki' / 'workspace'


def saved_workspace() -> Path | None:
    config = workspace_config()
    return Path(config.read_text().strip()) if config.is_file() else None


def default_workspace() -> Path:
    return saved_workspace() or Path.home() / '.save-post-wiki'
