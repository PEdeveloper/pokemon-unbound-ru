"""Russian FireRed glyph atlas extracted from the local reference ROM.

The reference ROM uses the same Gen III packed 2bpp tile format as Unbound,
but a cleaner compact Cyrillic typeface.  The atlas is stored compressed so
the project does not need to read the reference ROM during a build.
"""

from __future__ import annotations

import base64
import gzip


_TARGET_BYTES = (
    0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
    0x19, 0x1A, 0x1B, 0x1C, 0x1D, 0x1E, 0x20,
    *range(0xBB, 0xEF),
)

_ATLAS_GZIP_B64 = (
    "H4sIAAAAAAAC/6VWsW7bQAzNT8po7IWTgKhR9Qv5CRUNunBpBheo7hPyExoS70ahLrcog2FA5Z0lCzBPR+Zkbnd6JnmP5ON5OJM9Vo/5xe5ufu7sS/Zj/5e+ugv87OBtZ3/ag2nh/fYeDnDA1nTuq2U8VN52wPxDTrbF33G8rZyZDAqGp//FzOzjeELuYSDrGf4EgwJf+jhz2ITixwfzR8i/hcK/QM3wR3iHr9gs4c/DbI7FRP6uLN7eO05l/mYWWfw7FX9XFpl/4lR+/5lF5r+HkxpfBupvo+FvZpHh6zh/o+eJ/4zh/bmIz0yxsv4L910qHjIsLj3I7v2pleLvzdvFGP90Bq4GGo1/w97PvQvdRuInD90avPfvux9r0wbnVy7hPf8NUq0yPHUV/a9uflZQBvxvxfr7GKsvFe9iLE1ut3bH7nPzAN9EfE9dcnAW0g+Nf7J7spB+FHL/jNkv1L+i/6b+rYL9I/OXxfCa/h/nRLB+Ff1H8eNC/+rixxf74Yzd+1N7UtYv179O45/iHzuQ5X/U+cdnmgNHHr+fP4X4/uVkDE9nxO4e0/OnvQQH8f0u+0d4fxLnV0S/aCbAd/wn+B9oRygW9afW7Q8hPAr6/zrM9pQ9Mfxr5a1x96L/PlV/5i5i+ZOyQI1i/k6F1uAnFWLvV2v0Zzl+/EW51+r9L1E/riq0Bu9ViPG30ejPFEGIf41+XPO/T9OfyP6c6fGmXdd/6fq33L/j/uhUqEmJ334qfnxJ05/I+/upDB3l0CniD85fit+p0ElRv8/s/qjRn1mF0vQnkn/tFEjSn1mFPqs//wHZ3IkHgBAAAA=="
)

_ATLAS = gzip.decompress(base64.b64decode(_ATLAS_GZIP_B64))
RU_GLYPHS = {
    byte: _ATLAS[index * 64 : (index + 1) * 64]
    for index, byte in enumerate(_TARGET_BYTES)
}

RU_WIDTHS = {
    0x01: 7, 0x02: 6, 0x03: 6, 0x04: 6, 0x05: 6, 0x06: 6, 0x07: 6,
    0x19: 7, 0x1A: 6, 0x1B: 6, 0x1C: 6, 0x1D: 6, 0x1E: 6, 0x20: 6,
    **{byte: 6 for byte in range(0xBB, 0xEF)},
    0xD8: 5,
}

assert len(_ATLAS) == len(_TARGET_BYTES) * 64
assert len(RU_GLYPHS) == 66
