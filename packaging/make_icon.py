"""Gera packaging/jobradar.ico (radar azul) só com a biblioteca padrão.

Desenha cada tamanho com antisserrilhamento (4x4 amostras por pixel), grava
como PNG e junta tudo num .ico. Rodar: python packaging/make_icon.py
"""

import math
import struct
import zlib
from pathlib import Path

SIZES = (16, 24, 32, 48, 64, 128, 256)
BG = (31, 95, 191)  # --accent da interface (#1f5fbf)
FG = (255, 255, 255)
SWEEP = (120, 200, 255)


def _coverage(size: int, x: int, y: int) -> tuple[float, float, float]:
    """Fração do pixel coberta pelo fundo, pelo traço branco e pela varredura."""
    ss = 4
    bg = fg = sw = 0
    for sy in range(ss):
        for sx in range(ss):
            # coordenadas normalizadas: centro (0,0), borda em ±1
            u = ((x + (sx + 0.5) / ss) / size) * 2 - 1
            v = ((y + (sy + 0.5) / ss) / size) * 2 - 1
            # fundo: quadrado de cantos arredondados
            r = 0.36
            qx, qy = max(abs(u) - (1 - r), 0), max(abs(v) - (1 - r), 0)
            if qx * qx + qy * qy > r * r:
                continue
            bg += 1
            d = math.hypot(u, v)
            ang = math.atan2(-v, u)  # 0 = direita, sentido anti-horário
            w = 0.075 if size >= 48 else 0.11  # traço mais grosso nos pequenos
            rings = (0.70, 0.40) if size >= 32 else (0.68,)
            on_ring = any(abs(d - rr) < w / 2 for rr in rings)
            dot = d < (0.11 if size >= 32 else 0.16)
            beam = d < 0.70 and abs(math.sin(ang - math.radians(45)) * d) < w / 2 and math.cos(
                ang - math.radians(45)
            ) > 0
            blip = math.hypot(u - 0.14, v + 0.53) < (0.08 if size >= 32 else 0.12)
            if on_ring or dot or beam or blip:
                fg += 1
            elif d < 0.70 and 0 <= (ang - math.radians(45)) % (2 * math.pi) < math.radians(50):
                sw += 1
    n = ss * ss
    return bg / n, fg / n, sw / n


def _render(size: int) -> bytes:
    rows = []
    for y in range(size):
        row = bytearray([0])  # filtro PNG "nenhum"
        for x in range(size):
            a, f, s = _coverage(size, x, y)
            if a == 0:
                row += b"\0\0\0\0"
                continue
            mix = []
            for c in range(3):
                val = (BG[c] * (a - f - s) + FG[c] * f + SWEEP[c] * s * 0.55 + BG[c] * s * 0.45) / a
                mix.append(max(0, min(255, round(val))))
            row += bytes(mix) + bytes([round(a * 255)])
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def main() -> None:
    images = [(s, _render(s)) for s in SIZES]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, png in images:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        blobs += png
        offset += len(png)
    out = Path(__file__).with_name("jobradar.ico")
    out.write_bytes(header + entries + blobs)
    # cópia PNG grande para conferir o desenho e usar na janela/instalador
    out.with_suffix(".png").write_bytes(images[-1][1])
    print(f"{out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
