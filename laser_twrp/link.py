"""The executables of a ramdisk, and what each needs to link: its interpreter and the libraries it names."""

from __future__ import annotations

import struct
from pathlib import Path

IDENT = b"\x7fELF\x01\x01"
LOAD, DYNAMIC, INTERP = 1, 2, 3
EXECUTABLE = 2
NEEDED, SONAME, STRTAB = 1, 14, 5


def described(data: bytes) -> tuple[bool, str, tuple[str, ...], str]:
    """Of a 32-bit ELF: whether it is an executable, its soname, the libraries it names, and its interpreter."""
    if not data.startswith(IDENT):
        return False, "", (), ""
    kind = struct.unpack_from("<H", data, 16)[0]
    offset = struct.unpack_from("<I", data, 28)[0]
    stride, count = struct.unpack_from("<HH", data, 42)
    segments = [
        struct.unpack_from("<8I", data, offset + index * stride)
        for index in range(count)
    ]
    loads = [(s[2], s[1], s[4]) for s in segments if s[0] == LOAD]
    interpreter = next(
        (data[s[1] : s[1] + s[4]] for s in segments if s[0] == INTERP), b""
    )
    loader = interpreter.partition(b"\0")[0].decode()
    executable = kind == EXECUTABLE or bool(loader)
    soname, needed, table = None, [], None
    for segment in segments:
        if segment[0] != DYNAMIC:
            continue
        for position in range(segment[1], segment[1] + segment[4], 8):
            tag, value = struct.unpack_from("<iI", data, position)
            if tag == 0:
                break
            if tag == NEEDED:
                needed.append(value)
            elif tag == SONAME:
                soname = value
            elif tag == STRTAB:
                table = value
    if table is None:
        return executable, "", (), loader
    start = next(
        table - base + offset
        for base, offset, size in loads
        if base <= table < base + size
    )

    def string(where: int) -> str:
        return data[start + where : data.index(0, start + where)].decode()

    return (
        executable,
        string(soname) if soname is not None else "",
        tuple(string(n) for n in needed),
        loader,
    )


def unresolved(entries: list[tuple[str, bytes, bytes]]) -> list[str]:
    """Each executable's interpreter and chain of libraries, as far as one the ramdisk does not carry."""
    facts = {name: described(data) for name, _, data in entries}
    carried = {}
    for name, (_, soname, _, _) in facts.items():
        carried.setdefault(Path(name).name, name)
        if soname:
            carried.setdefault(soname, name)
    lost = set()

    def follow(path: str, chain: tuple[str, ...], read: frozenset[str]) -> None:
        # `chain` is the executable's path and, as `path` and the files before it name them, the libraries on the way.
        for library in facts[path][2]:
            where = carried.get(library)
            if where is None:
                lost.add(
                    chain[0] + " needs " + ", which needs ".join(chain[1:] + (library,))
                )
            elif where not in read:
                follow(where, (*chain, library), read | {where})

    for name in sorted(facts):
        executable, _, _, interpreter = facts[name]
        if not executable:
            continue
        if interpreter and interpreter.lstrip("/") not in facts:
            lost.add(name + " is run by " + interpreter + ", which is not in it")
        follow(name, (name,), frozenset())
    return sorted(lost)


def checked(entries: list[tuple[str, bytes, bytes]]) -> None:
    """Refuse a ramdisk in which an executable names an interpreter or a shared library that is not in it."""
    lost = unresolved(entries)
    if lost:
        raise ValueError(
            "The ramdisk does not carry what its executables need to start: "
            + "; ".join(lost)
        )
