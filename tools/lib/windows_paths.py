"""Extended local paths for file I/O only. Retain ordinary paths for CLI and config."""
import os
from pathlib import Path


def disk_path(path):
    path = Path(path)
    if os.name != "nt" or not path.is_absolute() or len(path.drive) != 2:
        return path
    if ".." in path.parts:
        raise ValueError("Unexpected parent component")
    return Path("\\\\?\\" + str(path))
