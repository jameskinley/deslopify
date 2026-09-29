import faulthandler
import logging
from pathlib import Path

LOG = logging.getLogger("deslopify")


def start(git_dir: Path) -> Path:
    path = git_dir / "deslopify" / "deslopify.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = open(path, "a", buffering=1)
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(asctime)s pid=%(process)d %(levelname)s %(message)s"))
    LOG.handlers[:] = [handler]
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    faulthandler.enable(stream)
    return path
