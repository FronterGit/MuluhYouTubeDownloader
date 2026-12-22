import base64
import math
import struct
import zlib


def rounded_background(width, height, radius, fill, border, border_width, background):
    """Render one opaque bitmap so Tk can draw a state without tiling it."""
    radius = min(radius, width // 2, height // 2)
    fill_rgb = bytes.fromhex(fill[1:])
    border_rgb = bytes.fromhex(border[1:])
    background_rgb = bytes.fromhex(background[1:])

    def pixel(dx, dy):
        distance = math.hypot(dx, dy)
        outside = min(1, max(0, radius + 0.5 - distance))
        inside = min(outside, max(0, radius - border_width + 0.5 - distance))
        return bytes(
            round(bg * (1 - outside) + edge * (outside - inside) + face * inside)
            for bg, edge, face in zip(background_rgb, border_rgb, fill_rgb)
        )

    pixels = bytearray()
    for y in range(height):
        distance_y = max(radius - y - 0.5, y + 0.5 - (height - radius), 0)
        edge = [pixel(radius - x - 0.5, distance_y) for x in range(radius)]
        center = pixel(0, distance_y) * (width - 2 * radius)
        pixels.append(0)
        pixels.extend(b"".join(edge) + center + b"".join(reversed(edge)))

    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")
    return base64.b64encode(png)
