"""GBA BIOS LZ77 (type 0x10) codec for graphics runtime patches.

The compressor never emits a back-reference with displacement 1, so its output
is also valid for ``LZ77UnCompVram``, which writes 16-bit units and therefore
cannot copy from the byte it is still assembling.
"""

from __future__ import annotations

LZ77_TYPE = 0x10
MAX_SIZE = 0xFFFFFF
_MIN_MATCH = 3
_MAX_MATCH = 18
_WINDOW = 0x1000
_MIN_DISP = 2
_MAX_CHAIN = 4096


def decompress(data: bytes, offset: int = 0) -> tuple[bytes, int]:
    """Decode one stream; return ``(payload, compressed_length)``."""
    if offset + 4 > len(data) or data[offset] != LZ77_TYPE:
        raise ValueError(f"no LZ77 header at 0x{offset:X}")
    size = data[offset + 1] | (data[offset + 2] << 8) | (data[offset + 3] << 16)
    out = bytearray()
    pos = offset + 4
    try:
        while len(out) < size:
            flags = data[pos]
            pos += 1
            for bit in range(7, -1, -1):
                if len(out) >= size:
                    break
                if flags & (1 << bit):
                    info = (data[pos] << 8) | data[pos + 1]
                    pos += 2
                    count = (info >> 12) + _MIN_MATCH
                    src = len(out) - ((info & 0x0FFF) + 1)
                    if src < 0:
                        raise ValueError(f"LZ77 reference before start at 0x{offset:X}")
                    for _ in range(count):
                        out.append(out[src])
                        src += 1
                else:
                    out.append(data[pos])
                    pos += 1
    except IndexError as exc:
        raise ValueError(f"truncated LZ77 stream at 0x{offset:X}") from exc
    return bytes(out[:size]), pos - offset


def compress(data: bytes) -> bytes:
    """Encode ``data`` as a VRAM-safe LZ77 stream padded to 4 bytes."""
    size = len(data)
    if size > MAX_SIZE:
        raise ValueError("LZ77 payload is too large")
    out = bytearray([LZ77_TYPE, size & 0xFF, (size >> 8) & 0xFF, (size >> 16) & 0xFF])
    chains: dict[bytes, list[int]] = {}
    pos = 0

    def remember(index: int) -> None:
        if index + _MIN_MATCH <= size:
            chains.setdefault(data[index:index + _MIN_MATCH], []).append(index)

    while pos < size:
        flag_index = len(out)
        out.append(0)
        flags = 0
        for bit in range(7, -1, -1):
            if pos >= size:
                break
            best_len = 0
            best_disp = 0
            limit = min(_MAX_MATCH, size - pos)
            if limit >= _MIN_MATCH:
                candidates = chains.get(data[pos:pos + _MIN_MATCH], ())
                checked = 0
                for cand in reversed(candidates):
                    disp = pos - cand
                    if disp > _WINDOW:
                        break
                    checked += 1
                    if checked > _MAX_CHAIN:
                        break
                    if disp < _MIN_DISP:
                        continue
                    length = _MIN_MATCH
                    while length < limit and data[cand + length] == data[pos + length]:
                        length += 1
                    if length > best_len:
                        best_len, best_disp = length, disp
                        if length == limit:
                            break
            if best_len >= _MIN_MATCH:
                flags |= 1 << bit
                info = ((best_len - _MIN_MATCH) << 12) | (best_disp - 1)
                out += bytes([info >> 8, info & 0xFF])
                for index in range(pos, pos + best_len):
                    remember(index)
                pos += best_len
            else:
                out.append(data[pos])
                remember(pos)
                pos += 1
        out[flag_index] = flags
    while len(out) % 4:
        out.append(0)
    return bytes(out)


def compress_smallest(data: bytes) -> bytes:
    """Encode ``data`` as the shortest VRAM-safe LZ77 stream.

    An optimal parse: each position keeps its longest back-reference (every
    shorter prefix of it is a valid reference too) and dynamic programming
    picks literals or references for the fewest bits, a literal costing nine
    bits and a reference seventeen, flag bits included. It is slower than
    :func:`compress` and is meant for streams that must stay inside the
    bytes the original used.
    """
    size = len(data)
    if size > MAX_SIZE:
        raise ValueError("LZ77 payload is too large")
    chains: dict[bytes, list[int]] = {}
    longest = [(0, 0)] * size
    for pos in range(size):
        limit = min(_MAX_MATCH, size - pos)
        best_len = best_disp = 0
        if limit >= _MIN_MATCH:
            for cand in reversed(chains.get(data[pos:pos + _MIN_MATCH], ())):
                disp = pos - cand
                if disp > _WINDOW:
                    break
                if disp < _MIN_DISP:
                    continue
                length = _MIN_MATCH
                while length < limit and data[cand + length] == data[pos + length]:
                    length += 1
                if length > best_len:
                    best_len, best_disp = length, disp
                    if length == limit:
                        break
        longest[pos] = (best_len, best_disp)
        if pos + _MIN_MATCH <= size:
            chains.setdefault(data[pos:pos + _MIN_MATCH], []).append(pos)

    cost = [0] * (size + 1)
    choice = [0] * size
    for pos in range(size - 1, -1, -1):
        cost[pos] = 9 + cost[pos + 1]
        choice[pos] = 1
        best_len, _disp = longest[pos]
        for length in range(_MIN_MATCH, best_len + 1):
            if 17 + cost[pos + length] < cost[pos]:
                cost[pos] = 17 + cost[pos + length]
                choice[pos] = length

    out = bytearray([LZ77_TYPE, size & 0xFF, (size >> 8) & 0xFF, (size >> 16) & 0xFF])
    pos = 0
    while pos < size:
        flag_index = len(out)
        out.append(0)
        flags = 0
        for bit in range(7, -1, -1):
            if pos >= size:
                break
            length = choice[pos]
            if length >= _MIN_MATCH:
                flags |= 1 << bit
                info = ((length - _MIN_MATCH) << 12) | (longest[pos][1] - 1)
                out += bytes([info >> 8, info & 0xFF])
                pos += length
            else:
                out.append(data[pos])
                pos += 1
        out[flag_index] = flags
    while len(out) % 4:
        out.append(0)
    return bytes(out)
