from __future__ import annotations

import random

import pytest

from lib.gba_lz77 import compress, decompress


def _backreference_displacements(stream: bytes) -> list[int]:
    size = stream[1] | (stream[2] << 8) | (stream[3] << 16)
    produced = 0
    pos = 4
    displacements = []
    while produced < size:
        flags = stream[pos]
        pos += 1
        for bit in range(7, -1, -1):
            if produced >= size:
                break
            if flags & (1 << bit):
                info = (stream[pos] << 8) | stream[pos + 1]
                pos += 2
                displacements.append((info & 0x0FFF) + 1)
                produced += (info >> 12) + 3
            else:
                pos += 1
                produced += 1
    return displacements


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"\x00" * 64,
        bytes(range(256)) * 3,
        b"PRESS START " * 40,
        bytes(random.Random(7).randrange(4) for _ in range(5000)),
    ],
)
def test_lz77_round_trip(payload):
    stream = compress(payload)

    assert stream[0] == 0x10
    assert len(stream) % 4 == 0
    assert decompress(stream)[0] == payload


def test_lz77_never_emits_displacement_one_for_vram():
    payload = b"\x11" * 300 + b"\x22\x33" * 200

    assert 1 not in _backreference_displacements(compress(payload))


def test_lz77_decompress_reports_consumed_length():
    stream = compress(b"abcabcabcabc" * 10)
    padded = stream + b"\xAA" * 8

    payload, consumed = decompress(padded)

    assert payload == b"abcabcabcabc" * 10
    assert consumed <= len(stream)


def test_lz77_rejects_missing_header():
    with pytest.raises(ValueError):
        decompress(b"\x11\x00\x00\x00")
