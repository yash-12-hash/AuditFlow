import hashlib
import hmac
import math
from dataclasses import dataclass
from io import BytesIO

import numpy as np
from PIL import Image


def compute_asset_fingerprint(
    secret_key: str,
    *,
    category: str,
    brand: str | None,
    model: str | None,
    color: str | None,
    serial_number: str | None,
    perceptual_hash: str | None,
) -> str:
    """
    Compute a keyed HMAC-SHA256 digital asset fingerprint over normalized attributes.
    Note: Fingerprinting aids candidate disambiguation and is NOT sole ownership proof.
    """
    parts = [
        category.strip().lower(),
        (brand or "").strip().lower(),
        (model or "").strip().lower(),
        (color or "").strip().lower(),
        (serial_number or "").strip().upper(),
        (perceptual_hash or "").strip().lower(),
    ]
    canonical = "|".join(parts).encode("utf-8")
    return hmac.new(secret_key.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


@dataclass
class ImageFeatures:
    perceptual_hash: str  # 64-bit dHash hex
    embedding: list[float]  # 32-dim L2-normalized visual descriptor


def compute_image_features(image_bytes: bytes) -> ImageFeatures:
    """Extract deterministic perceptual dHash and 32-dim color/spatial embedding via Pillow + NumPy."""
    img = Image.open(BytesIO(image_bytes)).convert("RGB")

    # 64-bit Difference Hash (dHash): 9x8 grayscale horizontal gradient
    gray = img.convert("L").resize((9, 8), Image.Resampling.BILINEAR)
    pixels = np.asarray(gray, dtype=np.int16)
    bits = (pixels[:, 1:] > pixels[:, :-1]).flatten()
    val = 0
    for b in bits:
        val = (val << 1) | int(bool(b))
    dhash = f"{val:016x}"

    # Lightweight 32-dim visual embedding: 24 RGB histogram bins + 8 spatial 2x2 luminance/edge stats
    small = img.resize((64, 64), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.float32) / 255.0
    hist_parts: list[np.ndarray] = []
    for ch in range(3):
        h, _ = np.histogram(arr[:, :, ch], bins=8, range=(0.0, 1.0))
        hist_parts.append(h.astype(np.float32))
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    quad_means = [
        float(lum[:32, :32].mean()),
        float(lum[:32, 32:].mean()),
        float(lum[32:, :32].mean()),
        float(lum[32:, 32:].mean()),
        float(lum[:32, :32].std()),
        float(lum[:32, 32:].std()),
        float(lum[32:, :32].std()),
        float(lum[32:, 32:].std()),
    ]
    vec = np.concatenate(hist_parts + [np.array(quad_means, dtype=np.float32)])
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec = vec / norm
    return ImageFeatures(perceptual_hash=dhash, embedding=[round(float(x), 6) for x in vec])


def visual_similarity(
    emb_a: list[float] | None,
    emb_b: list[float] | None,
    phash_a: str | None = None,
    phash_b: str | None = None,
) -> float | None:
    if not emb_a or not emb_b or len(emb_a) != len(emb_b):
        return None
    dot = sum(a * b for a, b in zip(emb_a, emb_b, strict=True))
    na = math.sqrt(sum(a * a for a in emb_a))
    nb = math.sqrt(sum(b * b for b in emb_b))
    cos = max(0.0, min(1.0, dot / (na * nb))) if na > 0 and nb > 0 else 0.0

    if phash_a and phash_b and len(phash_a) == len(phash_b):
        try:
            xor_bits = bin(int(phash_a, 16) ^ int(phash_b, 16)).count("1")
            phash_sim = max(0.0, 1.0 - xor_bits / 64.0)
            return round(0.75 * cos + 0.25 * phash_sim, 4)
        except ValueError:
            pass
    return round(cos, 4)


# --- Minimal Pure-Python ISO/IEC 18004 QR Code Version 3 (29x29, ECC-L, Byte mode) SVG Generator ---
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_ecc(data: list[int], nsym: int) -> list[int]:
    gen = [1]
    for i in range(nsym):
        nxt = [0] * (len(gen) + 1)
        for j, g in enumerate(gen):
            nxt[j] ^= g
            nxt[j + 1] ^= _gf_mul(g, _GF_EXP[i])
        gen = nxt
    res = list(data) + [0] * nsym
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data) :]


def generate_qr_svg(payload_text: str, box_size: int = 6) -> str:
    """
    Generate a standards-compliant Version 3 (29x29, ECC-L, up to 53 bytes) QR Code SVG.
    Never embed sensitive evidence inside the QR payload; encode only random opaque token/code.
    """
    raw = payload_text.encode("utf-8")[:53]
    # Data capacity for Version 3-L: 55 data codewords, 15 ECC codewords
    bits: list[int] = [0, 1, 0, 0]  # Byte mode indicator (0100)
    length = len(raw)
    for b in range(7, -1, -1):
        bits.append((length >> b) & 1)
    for byte in raw:
        for b in range(7, -1, -1):
            bits.append((byte >> b) & 1)
    # Terminator
    for _ in range(min(4, 55 * 8 - len(bits))):
        bits.append(0)
    while len(bits) % 8 != 0:
        bits.append(0)
    codewords = [
        sum(bits[i + j] << (7 - j) for j in range(8)) for i in range(0, len(bits), 8)
    ]
    pad_bytes = [0xEC, 0x11]
    idx = 0
    while len(codewords) < 55:
        codewords.append(pad_bytes[idx % 2])
        idx += 1
    ecc = _rs_ecc(codewords, 15)
    all_bytes = codewords + ecc

    size = 29
    mat = [[-1] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def place_finder(r0: int, c0: int) -> None:
        for r in range(-1, 8):
            for c in range(-1, 8):
                rr, cc = r0 + r, c0 + c
                if 0 <= rr < size and 0 <= cc < size:
                    reserved[rr][cc] = True
                    if 0 <= r <= 6 and 0 <= c <= 6:
                        is_dark = r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4)
                        mat[rr][cc] = 1 if is_dark else 0
                    else:
                        mat[rr][cc] = 0

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    # Alignment pattern at (22, 22) for Version 3
    for r in range(-2, 3):
        for c in range(-2, 3):
            rr, cc = 22 + r, 22 + c
            reserved[rr][cc] = True
            mat[rr][cc] = 1 if (abs(r) == 2 or abs(c) == 2 or (r == 0 and c == 0)) else 0

    # Timing patterns
    for i in range(8, size - 8):
        reserved[6][i] = reserved[i][6] = True
        mat[6][i] = mat[i][6] = 1 if i % 2 == 0 else 0

    # Dark module & format info reservation
    reserved[size - 8][8] = True
    mat[size - 8][8] = 1
    for i in range(9):
        if i != 6:
            reserved[8][i] = reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True

    # Place data bits (mask 0: (r + c) % 2 == 0)
    bit_stream: list[int] = []
    for byte in all_bytes:
        for b in range(7, -1, -1):
            bit_stream.append((byte >> b) & 1)

    bidx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[r][c]:
                    bit = bit_stream[bidx] if bidx < len(bit_stream) else 0
                    bidx += 1
                    mat[r][c] = bit ^ (1 if (r + c) % 2 == 0 else 0)
        upward = not upward
        col -= 2

    # Format info for ECC-L (01) + Mask 0 (000) -> 15-bit BCH: 0b111011111000100
    fmt = 0b111011111000100
    fmt_bits = [(fmt >> i) & 1 for i in range(14, -1, -1)]
    coords1 = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    coords2 = [(size - 1 - i, 8) for i in range(7)] + [(8, size - 8 + i) for i in range(8)]
    for i, (r, c) in enumerate(coords1):
        mat[r][c] = fmt_bits[i]
    for i, (r, c) in enumerate(coords2):
        mat[r][c] = fmt_bits[i]

    quiet = 2
    total_px = (size + quiet * 2) * box_size
    rects = []
    for r in range(size):
        for c in range(size):
            if mat[r][c] == 1:
                x = (c + quiet) * box_size
                y = (r + quiet) * box_size
                rects.append(f'<rect x="{x}" y="{y}" width="{box_size}" height="{box_size}"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total_px} {total_px}" '
        f'width="{total_px}" height="{total_px}" role="img" aria-label="Asset Handover QR Code">'
        f'<rect width="{total_px}" height="{total_px}" fill="#ffffff"/>'
        f'<g fill="#0f172a">{"".join(rects)}</g></svg>'
    )
