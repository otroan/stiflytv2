"""Lines out of a PMTiles file: just enough of a reading of the format (version 3) and of the vector tiles in it to get
the lines of one layer at the closest zoom, each with its fields. For UT.no's file of routes (`domain/utnotexts.py`),
which says the number of each route's page. Read from a file on the disk, trusted no further than its numbers."""
from __future__ import annotations

import gzip
import struct
from collections.abc import Iterator
from pathlib import Path


def _varint(b: bytes, i: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        c = b[i]
        i += 1
        value |= (c & 127) << shift
        shift += 7
        if c < 128:
            return value, i


def _directory(packed: bytes) -> list[tuple[int, int, int, int]]:
    """(tile id, run length, length, offset) of each entry; a run length of 0 is a further directory."""
    b = gzip.decompress(packed)
    n, i = _varint(b, 0)
    columns: list[list[int]] = []
    for _ in range(4):
        column = []
        for _ in range(n):
            v, i = _varint(b, i)
            column.append(v)
        columns.append(column)
    ids, runs, lengths, offsets = columns
    out, at = [], 0
    for k in range(n):
        at += ids[k]
        offset = out[-1][3] + out[-1][2] if offsets[k] == 0 and k else offsets[k] - 1
        out.append((at, runs[k], lengths[k], offset))
    return out


def _fields(b: bytes) -> Iterator[tuple[int, int | bytes]]:
    i = 0
    while i < len(b):
        key, i = _varint(b, i)
        kind = key & 7
        if kind == 0:
            value, i = _varint(b, i)
        elif kind == 2:
            n, i = _varint(b, i)
            value, i = b[i:i + n], i + n
        else:
            n = 4 if kind == 5 else 8
            value, i = b[i:i + n], i + n
        yield key >> 3, value


def _numbers(b: bytes) -> list[int]:
    out, i = [], 0
    while i < len(b):
        v, i = _varint(b, i)
        out.append(v)
    return out


def _place(tile: int, z: int) -> tuple[int, int]:
    """Where a tile lies, from its place on the curve that numbers those of its zoom (Hilbert's)."""
    x = y = 0
    s = 1
    while s < 1 << z:
        rx = 1 & (tile // 2)
        ry = 1 & (tile ^ rx)
        if ry == 0:
            if rx == 1:
                x, y = s - 1 - x, s - 1 - y
            x, y = y, x
        x, y = x + s * rx, y + s * ry
        tile //= 4
        s *= 2
    return x, y


def lines(path: Path, layer: str) -> Iterator[tuple[dict[str, str], list[list[tuple[float, float]]]]]:
    """The lines of a layer at the closest zoom: the fields that are words, and the lines, in web mercator's metres."""
    b = path.read_bytes()
    if b[:7] != b"PMTiles" or b[7] != 3 or b[97] != 2 or b[98] != 2:
        raise ValueError("not a PMTiles file as this one reads them")
    root, root_len, _, _, leaves, _, data = struct.unpack("<7Q", b[8:64])
    z = b[101]
    first = (4 ** z - 1) // 3
    todo, tiles = [(root, root_len)], []
    while todo:
        at, n = todo.pop()
        for tile, run, length, offset in _directory(b[at:at + n]):
            if run == 0:
                todo.append((leaves + offset, length))
            elif tile + run > first:
                tiles += [(t, length, offset) for t in range(max(tile, first), tile + run)]
    size = 2 * 20037508.342789244 / 2 ** z
    for tile, length, offset in tiles:
        tx, ty = _place(tile - first, z)
        for field, of in _fields(gzip.decompress(b[data + offset:data + offset + length])):
            if field != 3:
                continue
            parts: dict[int, list] = {}
            for k, v in _fields(of):
                parts.setdefault(k, []).append(v)
            if parts[1][0].decode() != layer:
                continue
            extent = parts.get(5, [4096])[0]
            keys = [k.decode() for k in parts.get(3, [])]
            words = [next((s.decode() for q, s in _fields(v) if q == 1), None) for v in parts.get(4, [])]
            for feature in parts.get(2, []):
                f = dict(_fields(feature))
                tags = _numbers(f.get(2, b""))
                said = {keys[k]: words[v] for k, v in zip(tags[::2], tags[1::2], strict=True) if words[v] is not None}
                yield said, [[(-20037508.342789244 + (tx + x / extent) * size, 20037508.342789244 - (ty + y / extent) * size) for x, y in line]
                             for line in _drawn(_numbers(f.get(4, b"")))]


def _drawn(commands: list[int]) -> list[list[tuple[int, int]]]:
    out: list[list[tuple[int, int]]] = []
    x = y = i = 0
    while i < len(commands):
        what, times = commands[i] & 7, commands[i] >> 3
        i += 1
        if what == 7:
            continue
        for _ in range(times):
            dx, dy = commands[i], commands[i + 1]
            i += 2
            x, y = x + ((dx >> 1) ^ -(dx & 1)), y + ((dy >> 1) ^ -(dy & 1))
            if what == 1:
                out.append([])
            out[-1].append((x, y))
    return [line for line in out if len(line) > 1]
