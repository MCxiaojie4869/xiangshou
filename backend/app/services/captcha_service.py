import base64
import secrets
import struct
import time
import zlib

CAPTCHA_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
CAPTCHA_DIGITS = "23456789"
CAPTCHA_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
CAPTCHA_TTL_SECONDS = 300
MAX_STORE_SIZE = 2000

_STORE: dict[str, tuple[str, float]] = {}

_FONT_5X7: dict[str, tuple[str, ...]] = {
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
}

_INK_PALETTE = [
    (10, 77, 70),
    (29, 78, 216),
    (180, 83, 9),
    (185, 28, 28),
    (67, 56, 202),
]


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _draw_line(
    buf: bytearray,
    width: int,
    height: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: tuple[int, int, int],
) -> None:
    dx = abs(x1 - x0)
    sx = 1 if x0 < x1 else -1
    dy = -abs(y1 - y0)
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    r, g, b = color
    while True:
        if 0 <= x0 < width and 0 <= y0 < height:
            idx = (y0 * width + x0) * 3
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def _render_captcha_png_data_url(code: str) -> str:
    width, height = 128, 44
    buf = bytearray(width * height * 3)

    # Soft light-mint horizontal gradient background
    for y in range(height):
        row_offset = y * width * 3
        for x in range(width):
            idx = row_offset + x * 3
            buf[idx] = 236 + (x * 12) // width
            buf[idx + 1] = 247 + (y * 6) // height
            buf[idx + 2] = 243 + (x * 9) // width

    # Subtle diagonal interference lines
    line_palette = [(164, 207, 196), (176, 203, 224), (218, 198, 170)]
    for _ in range(5):
        color = secrets.choice(line_palette)
        x0 = secrets.randbelow(30)
        y0 = secrets.randbelow(height)
        x1 = width - 1 - secrets.randbelow(30)
        y1 = secrets.randbelow(height)
        _draw_line(buf, width, height, x0, y0, x1, y1, color)

    # Soft noise dots
    for _ in range(50):
        nx = secrets.randbelow(width)
        ny = secrets.randbelow(height)
        idx = (ny * width + nx) * 3
        c = secrets.choice(line_palette)
        buf[idx] = c[0]
        buf[idx + 1] = c[1]
        buf[idx + 2] = c[2]

    # Render 4 characters scaled 3x from crisp 5x7 bitmaps
    scale = 3
    start_x = 12
    step_x = 27
    for pos, ch in enumerate(code):
        glyph = _FONT_5X7.get(ch)
        if not glyph:
            continue
        r, g, b = secrets.choice(_INK_PALETTE)
        jitter_y = secrets.randbelow(7) - 3
        ox = start_x + pos * step_x + (secrets.randbelow(3) - 1)
        oy = 11 + jitter_y
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit != "1":
                    continue
                for sy in range(scale):
                    py = oy + gy * scale + sy
                    if not (0 <= py < height):
                        continue
                    for sx in range(scale):
                        px = ox + gx * scale + sx
                        if not (0 <= px < width):
                            continue
                        idx = (py * width + px) * 3
                        buf[idx] = r
                        buf[idx + 1] = g
                        buf[idx + 2] = b

    raw_rows = bytearray()
    stride = width * 3
    for y in range(height):
        raw_rows.append(0)
        start = y * stride
        raw_rows.extend(buf[start : start + stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
    b64 = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _prune_store(now: float) -> None:
    expired = [cid for cid, (_, exp) in _STORE.items() if exp <= now]
    for cid in expired:
        _STORE.pop(cid, None)
    if len(_STORE) > MAX_STORE_SIZE:
        overflow = len(_STORE) - MAX_STORE_SIZE
        for cid in list(_STORE.keys())[:overflow]:
            _STORE.pop(cid, None)


def create_captcha() -> tuple[str, str, str, int]:
    """Generate a 4-character alphanumeric graphic captcha and store its TTL answer."""
    chars = [
        secrets.choice(CAPTCHA_DIGITS),
        secrets.choice(CAPTCHA_LETTERS),
        secrets.choice(CAPTCHA_ALPHABET),
        secrets.choice(CAPTCHA_ALPHABET),
    ]
    # Fisher-Yates shuffle with cryptographically random swaps
    for i in range(len(chars) - 1, 0, -1):
        j = secrets.randbelow(i + 1)
        chars[i], chars[j] = chars[j], chars[i]
    code = "".join(chars)

    now = time.monotonic()
    _prune_store(now)
    captcha_id = secrets.token_urlsafe(16)
    _STORE[captcha_id] = (code.upper(), now + CAPTCHA_TTL_SECONDS)
    image_base64 = _render_captcha_png_data_url(code)
    return captcha_id, code, image_base64, CAPTCHA_TTL_SECONDS


def verify_and_consume_captcha(
    captcha_id: str | None,
    captcha_code: str | None,
) -> bool:
    """Validate and immediately consume a graphic captcha pair (case-insensitive)."""
    cid = (captcha_id or "").strip()
    ccode = (captcha_code or "").strip().upper()
    if not cid or not ccode:
        return False
    record = _STORE.pop(cid, None)
    if record is None:
        return False
    expected, expires_at = record
    if expires_at <= time.monotonic():
        return False
    return secrets.compare_digest(expected, ccode)
