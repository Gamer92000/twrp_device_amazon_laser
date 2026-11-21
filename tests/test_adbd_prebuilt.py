from __future__ import annotations

import json
import stat
import struct
import zipfile
from typing import TYPE_CHECKING

import pytest

from laser_twrp import adbd_prebuilt
from laser_twrp.adbd_prebuilt import (
    BINARY,
    GCC,
    LINK,
    NINJA,
    inputs,
    linked,
    prebuilt,
)

if TYPE_CHECKING:
    import pathlib

OBJ = "out/target/product/generic/obj"
LIBS = OBJ + "/STATIC_LIBRARIES"
REVISION = "2aca93e0f2c5183edef31574ec8e76ec856d3e48"
GRAPH = f"""\
build {LINK}: rule1 {OBJ}/lib/crtbegin_static.o {OBJ}/EXECUTABLES/adbd_intermediates/main.o \
{LIBS}/libx_intermediates/libx.a {LIBS}/libc_intermediates/libc.a {LIBS}/libg_intermediates/libg.a \
| {OBJ}/lib/libc.so.toc
build {OBJ}/EXECUTABLES/adbd_intermediates/main.o: rule2 system/core/adb/daemon/main.cpp
build {LIBS}/libx_intermediates/libx.a: rule3 {LIBS}/libx_intermediates/x.o
build {LIBS}/libx_intermediates/x.o: rule2 system/core/x/x.c
build {LIBS}/libc_intermediates/libc.a: rule3 {LIBS}/libc_intermediates/c.o \
{LIBS}/libc_common_intermediates/libc_common.a
build {LIBS}/libc_common_intermediates/libc_common.a: rule3 {LIBS}/libc_common_intermediates/cc.o
build {LIBS}/libc_common_intermediates/cc.o: rule2 bionic/libc/bionic/cc.cpp
build {LIBS}/libc_intermediates/c.o: rule2 bionic/libc/bionic/c.c
build {LIBS}/libg_intermediates/libg.a: rule3 {LIBS}/libg_intermediates/g.o
build {LIBS}/libg_intermediates/g.o: rule2 {LIBS}/libg_intermediates/gen.c
"""


def daemon(*, types=(), markers=(b"ro.adb.secure", b"service.adb.root"), extra=b""):
    """A static ARM32 ELF carrying the strings `check` looks for, and nothing else."""
    header = bytearray(52)
    header[:7] = b"\x7fELF\x01\x01\x01"
    struct.pack_into("<HH", header, 16, 2, 40)
    struct.pack_into("<I", header, 28, 52)
    struct.pack_into("<HH", header, 42, 32, len(types))
    body = b"".join(marker + b"\0" for marker in markers)
    body += REVISION[:12].encode() + b"-android\0" + extra
    return bytes(header) + b"".join(struct.pack("<I", kind) for kind in types) + body


@pytest.fixture
def tree(tmp_path: pathlib.Path) -> pathlib.Path:
    binary = tmp_path / BINARY
    binary.parent.mkdir(parents=True)
    binary.write_bytes(daemon())
    (tmp_path / NINJA).write_text(GRAPH)
    (tmp_path / GCC).mkdir(parents=True)
    (tmp_path / GCC / "COPYING.RUNTIME").write_text(
        "GCC RUNTIME LIBRARY EXCEPTION\n\nGrant.\n"
    )
    (tmp_path / "system/core").mkdir(parents=True)
    (tmp_path / "system/core/NOTICE").write_text("Apache, for system/core\n")
    (tmp_path / "bionic/libc").mkdir(parents=True)
    (tmp_path / "bionic/libc/NOTICE").write_text("Bionic libc notice\n")
    return tmp_path


def packed(tmp_path: pathlib.Path) -> pathlib.Path:
    return tmp_path / "packed" / f"laser-adbd-{adbd_prebuilt.sha(daemon())[:8]}.zip"


def test_linked_follows_archives_in_link_order_without_repeats():
    assert [archive.rsplit("/", 1)[1] for archive in linked(inputs(GRAPH))] == [
        "libx.a",
        "libc.a",
        "libg.a",
        "libc_common.a",
    ]


def test_archive_is_deterministic_and_names_the_daemon_by_its_hash(
    tree: pathlib.Path, tmp_path: pathlib.Path
):
    manifest = prebuilt(tree=tree, output=tmp_path / "packed")
    prebuilt(tree=tree, output=tmp_path / "again")
    archive = packed(tmp_path)
    assert archive.read_bytes() == (tmp_path / "again" / archive.name).read_bytes()
    with zipfile.ZipFile(archive) as zipped:
        infos = zipped.infolist()
        assert [info.filename for info in infos] == ["NOTICE.txt", "adbd", "adbd.json"]
        assert [stat.S_IMODE(info.external_attr >> 16) for info in infos] == [
            0o644,
            0o755,
            0o644,
        ]
        assert zipped.read("adbd") == daemon()
        assert json.loads(zipped.read("adbd.json")) == manifest
    assert manifest["aosp"] == adbd_prebuilt.AOSP
    assert manifest["core"] == REVISION
    assert manifest["patch"] == adbd_prebuilt.PATCH
    assert manifest["files"]["adbd"] == {
        "sha256": adbd_prebuilt.sha(daemon()),
        "size": len(daemon()),
    }
    assert manifest["archives"] == ["libx.a", "libc.a", "libg.a", "libc_common.a"]
    assert (tmp_path / "packed/SHA256SUMS").read_text() == (
        adbd_prebuilt.sha(archive.read_bytes()) + "  " + archive.name + "\n"
    )


def test_notices_group_archives_by_notice_and_name_the_generated_tables(
    tree: pathlib.Path, tmp_path: pathlib.Path
):
    prebuilt(tree=tree, output=tmp_path / "packed")
    with zipfile.ZipFile(packed(tmp_path)) as zipped:
        notice = zipped.read("NOTICE.txt").decode()
    assert "[libgcc.a]\n" in notice
    assert "GCC RUNTIME LIBRARY EXCEPTION\n\nGrant." in notice
    assert "[libx.a]\nsystem/core/NOTICE\nApache, for system/core" in notice
    assert "[libc.a libc_common.a]\nbionic/libc/NOTICE\nBionic libc notice" in notice
    assert notice.count("Bionic libc notice") == 1
    assert "[libg.a]\nTables this build generates" in notice
    assert notice.endswith("\n")


def test_pack_refuses_an_output_directory_that_exists(
    tree: pathlib.Path, tmp_path: pathlib.Path
):
    (tmp_path / "packed").mkdir()
    with pytest.raises(FileExistsError):
        prebuilt(tree=tree, output=tmp_path / "packed")


@pytest.mark.parametrize("kind", [2, 3])
def test_pack_rejects_a_daemon_that_is_not_static(
    tree: pathlib.Path, tmp_path: pathlib.Path, kind: int
):
    (tree / BINARY).write_bytes(daemon(types=(kind,)))
    with pytest.raises(ValueError, match="not static"):
        prebuilt(tree=tree, output=tmp_path / "packed")


def test_pack_rejects_a_daemon_that_keeps_the_verity_services(
    tree: pathlib.Path, tmp_path: pathlib.Path
):
    (tree / BINARY).write_bytes(daemon(extra=b"fec: \0"))
    with pytest.raises(
        ValueError, match="Build adbd with adbd/patches/" + adbd_prebuilt.PATCH
    ):
        prebuilt(tree=tree, output=tmp_path / "packed")


def test_pack_rejects_a_daemon_without_the_root_switch(
    tree: pathlib.Path, tmp_path: pathlib.Path
):
    (tree / BINARY).write_bytes(daemon(markers=(b"ro.adb.secure",)))
    with pytest.raises(ValueError, match="Not a userdebug daemon"):
        prebuilt(tree=tree, output=tmp_path / "packed")


def test_pack_rejects_a_daemon_from_another_system_core(
    tree: pathlib.Path, tmp_path: pathlib.Path
):
    data = daemon().replace(REVISION[:12].encode(), b"000000000000")
    (tree / BINARY).write_bytes(data)
    with pytest.raises(ValueError, match="pinned system/core"):
        prebuilt(tree=tree, output=tmp_path / "packed")
