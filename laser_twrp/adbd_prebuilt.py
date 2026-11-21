"""Package the ADB daemon Firebreak installs into rooted A: the static ARM32
`adbd` that `adbd/build.sh` builds from AOSP android-7.1.1_r58, with the
notices of every archive linked into it, as one archive to publish.

Nothing in it is Amazon's. It is AOSP code under permissive licences: the
build leaves out the remount and verity services, which are what link
Android 7.1's LGPL Reed-Solomon library (RELEASING.md, "The ADB daemon").
The same sources give the same daemon, so the archive is named by its hash.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

AOSP = "android-7.1.1_r58"
BINARY = "out/target/product/generic/root/sbin/adbd"
GCC = "prebuilts/gcc/linux-x86/arm/arm-linux-androideabi-4.9"
LINK = "out/target/product/generic/obj/EXECUTABLES/adbd_intermediates/LINKED/adbd"
MANIFEST = Path(__file__).resolve().parent.parent / "adbd/manifests/pinned.xml"
NINJA = "out/build-aosp_arm.ninja"
PATCH = "system-core-adb-no-verity.patch"
# What a userdebug daemon acts on, and what the patch takes out.
REQUIRED = (b"ro.adb.secure", b"service.adb.root")
REMOVED = (b"disable-verity:", b"fec: ")
SOURCE = re.compile(r"\.(c|cc|cpp|S|s)$")
STAMP = (1980, 1, 1, 0, 0, 0)


def inputs(ninja: str) -> dict[str, list[str]]:
    """Of each build rule in the build's ninja file, what it takes as explicit inputs."""
    return {
        build: deps.split()
        for build, deps in re.findall(r"(?m)^build (\S+): \w+ ([^|\n]*)", ninja)
    }


def linked(inputs: dict[str, list[str]]) -> list[str]:
    """The archives adbd links, and the archives those are made of, in link order."""
    archives: list[str] = []
    pending = [LINK]
    while pending:
        for dependency in inputs.get(pending.pop(0), ()):
            if dependency.endswith(".a") and dependency not in archives:
                archives.append(dependency)
                pending.append(dependency)
    return archives


def project_notice(*, tree: Path, source: str, projects: list[str]):
    """A source file's NOTICE file, and its path: from the file's directory up to its project's."""
    project = max(
        (p for p in projects if source.startswith(p + "/")), key=len, default=None
    )
    if project is None:
        return None
    parts = Path(source).parts
    for count in range(len(parts) - 1, len(Path(project).parts) - 1, -1):
        path = Path(*parts[:count]) / "NOTICE"
        if (tree / path).is_file():
            return str(path), (tree / path).read_text()
    return None


def notice(
    *, tree: Path, archive: str, inputs: dict[str, list[str]], projects: list[str]
):
    """The NOTICE file of an archive's project, and its path; or None."""
    build = next((b for b in inputs if b.endswith("/" + archive)), None)
    for dependency in inputs.get(build, ()):
        source = next((d for d in inputs.get(dependency, ()) if SOURCE.search(d)), None)
        if source is None:
            continue
        found = project_notice(tree=tree, source=source, projects=projects)
        if found is not None:
            return found
    return None


def notices(*, tree: Path, inputs: dict[str, list[str]], projects: list[str]) -> str:
    """NOTICE.txt: every archive linked into adbd, grouped by the NOTICE file covering it."""
    groups: dict[str, list[str]] = {}
    texts: dict[str, tuple[str, str]] = {}
    for archive in linked(inputs):
        name = archive.rsplit("/", 1)[1]
        found = notice(tree=tree, archive=name, inputs=inputs, projects=projects)
        key = "" if found is None else hashlib.sha256(found[1].encode()).hexdigest()
        groups.setdefault(key, []).append(name)
        if found is not None:
            texts[key] = found
    lines = [
        "Notices for adbd",
        "================",
        "",
        f"AOSP {AOSP} `system/core/adb`, built by this repository's `adbd/build.sh` into a",
        f"static ARM32 executable with its patch `adbd/patches/{PATCH}`, which leaves out the",
        "remount and verity services and with them external/fec (LGPL). Each group of archives",
        "below is followed by the NOTICE file of the project its code comes from; that file is",
        "the project's own statement of its licences and copyrights.",
        f"Source: https://android.googlesource.com/platform/manifest at {AOSP}, at the commits",
        "adbd/manifests/pinned.xml names; the build's toolchains are AOSP's prebuilts.",
        "",
        "[libgcc.a]",
        f"The GCC 4.9 runtime library, from AOSP's {GCC}: GNU General Public License version",
        "3 with the GCC Runtime Library Exception below, which applies to this combined work.",
        "Source: https://gcc.gnu.org, the GCC 4.9 release.",
        (tree / GCC / "COPYING.RUNTIME").read_text().rstrip(),
        "",
    ]
    for key, names in groups.items():
        lines.append("[" + " ".join(names) + "]")
        if key == "":
            lines += [
                "Tables this build generates from the kernel's headers; no notice file.",
                "",
            ]
            continue
        path, text = texts[key]
        lines += [path, text.rstrip(), ""]
    return "\n".join(lines) + "\n"


def check(data: bytes, *, revision: str) -> None:
    require(
        data[:7] == b"\x7fELF\x01\x01\x01", "adbd is not a little-endian 32-bit ELF"
    )
    kind, machine = struct.unpack_from("<HH", data, 16)
    require((kind, machine) == (2, 40), "adbd is not an ARM executable")
    start = struct.unpack_from("<I", data, 28)[0]
    size, count = struct.unpack_from("<HH", data, 42)
    types = {
        struct.unpack_from("<I", data, start + index * size)[0]
        for index in range(count)
    }
    require(
        not types & {2, 3}, "adbd has a dynamic section or an interpreter: not static"
    )
    for marker in REQUIRED:
        require(marker in data, "Not a userdebug daemon: " + repr(marker))
    for marker in REMOVED:
        require(marker not in data, "Build adbd with adbd/patches/" + PATCH)
    require(
        revision.encode() + b"-android" in data,
        "adbd was not built from pinned system/core",
    )


def prebuilt(*, tree: Path, output: Path) -> dict:
    projects = ET.parse(MANIFEST).getroot().findall("project")
    revision = next(
        p.get("revision") for p in projects if p.get("path") == "system/core"
    )
    data = (tree / BINARY).read_bytes()
    check(data, revision=revision[:12])
    inputs_ = inputs((tree / NINJA).read_text())
    paths = [p.get("path") for p in projects]
    files = {
        "NOTICE.txt": notices(tree=tree, inputs=inputs_, projects=paths).encode(),
        "adbd": data,
    }
    manifest = {
        "aosp": AOSP,
        "archives": [a.rsplit("/", 1)[1] for a in linked(inputs_)],
        "core": revision,
        "files": {
            name: {"sha256": sha(content), "size": len(content)}
            for name, content in files.items()
        },
        "format": 1,
        "patch": PATCH,
        "product": "laser",
    }
    name = f"laser-adbd-{sha(data)[:8]}.zip"
    output.mkdir(parents=True, exist_ok=False)
    archive = output / name
    members = {**files, "adbd.json": (json.dumps(manifest, indent=2) + "\n").encode()}
    with zipfile.ZipFile(archive, "w") as zipped:
        for member, content in sorted(members.items()):
            info = zipfile.ZipInfo(member, date_time=STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100755 if member == "adbd" else 0o100644) << 16
            zipped.writestr(info, content)
    digest = sha(archive.read_bytes())
    (output / "SHA256SUMS").write_text(f"{digest}  {name}\n")
    print(f"{name}  {archive.stat().st_size} bytes  sha256 {digest}")
    print(f"adbd  {len(data)} bytes  sha256 {sha(data)}")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tree", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    try:
        prebuilt(tree=args.tree, output=args.output)
    except (OSError, ValueError, StopIteration) as error:
        parser.exit(1, f"laser_twrp.adbd_prebuilt: {error}\n")


def require(condition: bool, message: str) -> None:  # ruff: ignore[boolean-type-hint-positional-argument]
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


if __name__ == "__main__":
    main()
