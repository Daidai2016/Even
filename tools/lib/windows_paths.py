"""Extended local paths for file I/O only. Retain ordinary paths for CLI and config."""
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path


def disk_path(path):
    path = Path(path)
    if os.name != "nt" or not path.is_absolute() or len(path.drive) != 2:
        return path
    if ".." in path.parts:
        raise ValueError("Unexpected parent component")
    return Path("\\\\?\\" + str(path))


@contextmanager
def cli_tempdir():
    """Give Git a normal path, but let Python remove deep and read-only descendants."""
    parent = Path(tempfile.gettempdir()).absolute()
    temp = tempfile.TemporaryDirectory(dir=disk_path(parent))
    try:
        yield parent / Path(temp.name).name
    finally:
        try:
            temp.cleanup()
        except OSError as exc:
            # Do not mask the operation's error or report a completed install as failed.
            print(f"警告：临时目录清理失败（{type(exc).__name__}），请检查 {temp.name}。", flush=True)
