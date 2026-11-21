"""Write the lean, commit-pinned manifest `adbd/build.sh` syncs from an
official AOSP manifest: the named projects, and only those.

    curl -sS "https://android.googlesource.com/platform/manifest/+/refs/tags/<tag>/default.xml?format=TEXT" \
      | base64 -d > official.xml
    python3 adbd/pin_manifest.py official.xml <tag> manifests/pinned.xml <project path>...

Each project's tag is resolved to a commit with `git ls-remote`, so the result
holds the commits the tagged release had. Run it only to change the project
list or the tag; `build.sh` reads the manifest and never needs the network
beyond the sync.
"""

from __future__ import annotations

import argparse
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

REMOTE = "https://android.googlesource.com/"


def pin(*, official: Path, tag: str, wanted: list[str]) -> str:
    projects = {p.get("path"): p for p in ET.parse(official).getroot().iter("project")}
    missing = [path for path in wanted if path not in projects]
    if missing:
        raise ValueError("Not in the official manifest: " + ", ".join(missing))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f"<!-- AOSP {tag}, each project pinned by adbd/pin_manifest.py to the commit its tag held: ",
        "     the projects an adbd build needs, and no more. -->",
        "<manifest>",
        "",
        '  <remote  name="aosp"',
        f'           fetch="{REMOTE}" />',
        f'  <default revision="{tag}"',
        '           remote="aosp"',
        '           sync-j="4" />',
        "",
    ]
    for path in wanted:
        project = projects[path]
        name = project.get("name")
        revision = commit(name=name, tag=tag)
        attrs = f'path="{path}" name="{name}" revision="{revision}"'
        for key in ("groups", "clone-depth"):
            if project.get(key):
                attrs += f' {key}="{project.get(key)}"'
        if not list(project):
            lines.append(f"  <project {attrs} />")
            continue
        lines.append(f"  <project {attrs}>")
        for child in project:
            lines.append(
                f'    <{child.tag} src="{child.get("src")}" dest="{child.get("dest")}" />'
            )
        lines.append("  </project>")
    lines += ["</manifest>", ""]
    return "\n".join(lines)


def commit(*, name: str, tag: str) -> str:
    refs = [f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}"]
    output = subprocess.run(
        ["git", "ls-remote", REMOTE + name, *refs],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    pointed = dict(zip(output[1::2], output[0::2], strict=True))
    resolved = pointed.get(refs[1], pointed.get(refs[0]))
    if not resolved:
        raise ValueError("No such tag: " + tag + " in " + name)
    return resolved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("official", type=Path)
    parser.add_argument("tag")
    parser.add_argument("output", type=Path)
    parser.add_argument("projects", nargs="+")
    args = parser.parse_args()
    try:
        text = pin(official=args.official, tag=args.tag, wanted=args.projects)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"adbd/pin_manifest.py: {error}\n")
    args.output.write_text(text)
    print(f"Pinned {len(args.projects)} projects of {args.tag} in {args.output}")


if __name__ == "__main__":
    main()
