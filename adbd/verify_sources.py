"""Check every synced project against the committed source lock."""

from __future__ import annotations

import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent / "manifests/pinned.xml"


def verify(tree: Path) -> None:
    projects = ET.parse(MANIFEST).getroot().findall("project")
    for project in projects:
        revision = project.attrib["revision"]
        if not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError("Unpinned project: " + project.attrib["name"])
        path = tree / project.attrib["path"]
        actual = subprocess.check_output(
            ["git", "-C", str(path), "rev-parse", "HEAD"], text=True
        ).strip()
        if actual != revision:
            raise ValueError("Source revision differs: " + str(path))
    print(f"Verified {len(projects)} pinned source revisions")


if __name__ == "__main__":
    try:
        verify(Path(sys.argv[1]))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"adbd/verify_sources.py: {error}")
