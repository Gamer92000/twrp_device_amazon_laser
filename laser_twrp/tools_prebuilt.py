"""Package the tool Firebreak gives the Echo to patch its SELinux policy in recovery,
where TWRP has none, as one archive to publish.

`magiskpolicy` is topjohnwu's Magisk, taken unmodified from its APK, which `--fetch`
downloads pinned. Firebreak makes the rooted system image itself, on the computer, so this
is the one program of the route the Echo runs in recovery. The tool is under the GPL, so
the archive carries its licence and names where its source is (RELEASING.md, "The policy
tool").

    python3 -m laser_twrp.tools_prebuilt --fetch work/inputs
    python3 -m laser_twrp.tools_prebuilt --policy work/inputs/magiskpolicy32 --output work/tools-prebuilt
"""

from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

from laser_twrp import firmware

LICENSES = Path(__file__).resolve().parent.parent / "licenses"
# lib/armeabi-v7a/libmagiskpolicy.so of the pinned APK
POLICY_SHA = "e5fafc1fa9486950ce9ba476f5723754d260014515ced72b4560238e6c560f3a"
MAGISK = "v30.7"
MAGISK_URL = (
    "https://github.com/topjohnwu/Magisk/releases/download/v30.7/Magisk-v30.7.apk"
)
SOURCE = (
    "magiskpolicy: libmagiskpolicy.so from Magisk",
    MAGISK,
    "GPL-3.0",
    MAGISK_URL,
    "e0d32d2123532860f97123d927b1bb86c4e08e6fd8a48bfc6b5bee0afae9ebd5",
    "GPL-3.0.txt",
)
STAMP = (1980, 1, 1, 0, 0, 0)


def fetch(work: Path) -> Path:
    """The policy tool out of Magisk's APK, the APK downloaded to `work` and checked by its hash;
    the file to pack, `work/magiskpolicy32`."""
    work.mkdir(parents=True, exist_ok=True)
    apk = work / MAGISK_URL.rsplit("/", 1)[1]
    firmware.download(MAGISK_URL, apk, SOURCE[4])
    with zipfile.ZipFile(apk) as archive:
        policy = archive.read("lib/armeabi-v7a/libmagiskpolicy.so")
    require(
        hashlib.sha256(policy).hexdigest() == POLICY_SHA, "Unexpected policy executable"
    )
    tool = work / "magiskpolicy32"
    tool.write_bytes(policy)
    tool.chmod(0o755)
    return tool


def built(*, policy: Path, output: Path) -> dict:
    files = {"magiskpolicy": policy.read_bytes()}
    require(
        hashlib.sha256(files["magiskpolicy"]).hexdigest() == POLICY_SHA,
        "Unexpected policy executable",
    )
    manifest = {
        "files": {
            name: {"sha256": sha(data), "size": len(data)}
            for name, data in sorted(files.items())
        },
        "format": 1,
        "magisk": MAGISK,
        "product": "laser",
    }
    name = "laser-tools-" + identity(manifest["files"]) + ".zip"
    members = {
        **files,
        "NOTICE.txt": notice().encode(),
        "tools.json": (json.dumps(manifest, indent=2) + "\n").encode(),
    }
    output.mkdir(parents=True, exist_ok=False)
    archive = output / name
    with zipfile.ZipFile(archive, "w") as zipped:
        for member, data in sorted(members.items()):
            info = zipfile.ZipInfo(member, date_time=STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100755 if member in files else 0o100644) << 16
            zipped.writestr(info, data)
    digest = sha(archive.read_bytes())
    (output / "SHA256SUMS").write_text(f"{digest}  {name}\n")
    print(f"{name}  {archive.stat().st_size} bytes  sha256 {digest}")
    for member, data in sorted(files.items()):
        print(f"{member}  {len(data)} bytes  sha256 {sha(data)}")
    return manifest


def identity(files: dict) -> str:
    lines = "".join(
        f"{name}:{entry['sha256']}\n" for name, entry in sorted(files.items())
    )
    return hashlib.sha256(lines.encode()).hexdigest()[:8]


def notice() -> str:
    title, version, licence, url, digest, text = SOURCE
    return (
        "\n".join(
            [
                "Notices for the policy tool",
                "=============================",
                "",
                "Firebreak gives this one ARM32 program to the Echo (4th Generation), which its",
                "recovery runs to patch the SELinux policy of the rooted system image Firebreak makes",
                "on the computer. magiskpolicy is topjohnwu's, taken unmodified from his Magisk APK,",
                "under the licence named with it below, whose full text follows.",
                "",
                f"Corresponding source of magiskpolicy: Magisk {MAGISK}, GPL-3.0,",
                "  https://github.com/topjohnwu/Magisk/tree/v30.7",
                f"  its APK: {url}",
                f"  sha256 {digest}",
                "  the file is lib/armeabi-v7a/libmagiskpolicy.so, unmodified.",
                "",
                f"[{title.strip()} {version}: {licence}]",
                (LICENSES / text).read_text().rstrip(),
                "",
            ]
        )
        + "\n"
    )


def require(condition: bool, message: str) -> None:  # ruff: ignore[boolean-type-hint-positional-argument]
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", type=Path, help="download Magisk's APK here")
    for name in ("policy", "output"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    try:
        if args.fetch is not None and args.policy is None and args.output is None:
            print(fetch(args.fetch))
        elif args.fetch is None and args.policy is not None and args.output is not None:
            built(policy=args.policy, output=args.output)
        else:
            parser.error("--fetch DIRECTORY, or --policy FILE with --output DIRECTORY")
    except (OSError, ValueError) as error:
        parser.exit(1, f"laser_twrp.tools_prebuilt: {error}\n")


if __name__ == "__main__":
    main()
