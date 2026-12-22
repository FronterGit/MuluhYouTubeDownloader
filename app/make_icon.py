import struct
import zlib
from pathlib import Path


def chunk(name, data):
    return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))


size = 64
rows = []
for y in range(size):
    row = bytearray([0])
    for x in range(size):
        cx = min(max(x, 15), 48)
        cy = min(max(y, 15), 48)
        alpha = 255 if (x - cx) ** 2 + (y - cy) ** 2 <= 15 ** 2 else 0
        shaft = 29 <= x <= 34 and 14 <= y <= 44
        arrow = 30 <= y <= 48 and abs(abs(x - 31.5) - (45 - y)) <= 3.5
        color = (228, 210, 174) if shaft or arrow else (81, 58, 45)
        row.extend((*color, alpha))
    rows.append(row)
png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
png += chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b"")
header = struct.pack("<HHHBBBBHHII", 0, 1, 1, size, size, 0, 0, 1, 32, len(png), 22)
Path(__file__).with_name("reeldrop.ico").write_bytes(header + png)
