import json
import re
import subprocess
import sys
from importlib.metadata import distribution, version

Release = tuple[int, int, int]

RELEASE_TAG = re.compile(r"refs/tags/v(\d+)\.(\d+)\.(\d+)$")


def label(release: Release) -> str:
    return ".".join(map(str, release))


def installed() -> Release:
    major, minor, patch = (int(part) for part in version("deslopify").split(".")[:3])
    return major, minor, patch


def source() -> str:
    urls = dict(entry.split(", ", 1) for entry in distribution("deslopify").metadata.get_all("Project-URL") or [])
    return urls["Source"]


def latest_release(url: str) -> Release | None:
    refs = subprocess.run(["git", "ls-remote", "--tags", "--refs", url], check=True, capture_output=True, text=True).stdout
    releases = [tuple(int(part) for part in match.groups()) for line in refs.splitlines() if (match := RELEASE_TAG.search(line))]
    return max(releases, default=None)


def is_editable() -> bool:
    direct_url = distribution("deslopify").read_text("direct_url.json")
    return bool(direct_url) and json.loads(direct_url).get("dir_info", {}).get("editable", False)


def install(url: str, release: Release) -> None:
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
                    f"deslopify @ git+{url}@v{label(release)}"], check=True)
