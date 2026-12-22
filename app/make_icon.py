import struct
import zlib
from pathlib import Path


RED = (255, 0, 51, 255)
WHITE = (255, 255, 255, 255)
TRANSPARENT = (0, 0, 0, 0)
SIZES = (16, 20, 24, 28, 32, 36, 40, 44, 48, 56, 64, 72, 80, 96, 128, 256)


def chunk(name, data):
    return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))


def color_at(x, y, shaft_half_width):
    # Draw against a 64 by 64 canvas so each Windows icon size has the same proportions.
    if not (4 <= x <= 60 and 14 <= y <= 50):
        return TRANSPARENT
    corner_x = x - min(max(x, 12), 52)
    corner_y = y - min(max(y, 22), 42)
    if corner_x ** 2 + corner_y ** 2 > 8 ** 2:
        return TRANSPARENT
    shaft = abs(x - 32) <= shaft_half_width and 21 <= y <= 36
    arrowhead = 33 <= y <= 43 and abs(x - 32) <= 43 - y
    return WHITE if shaft or arrowhead else RED


def image(size):
    pixels = bytearray()
    step = 64 / size
    shaft_half_width = max(1, round(2.75 / step)) * step if size <= 48 else 2.75
    offsets = (0.125, 0.375, 0.625, 0.875)
    for y in range(size):
        pixels.append(0)
        for x in range(size):
            samples = [color_at((x + dx) * step, (y + dy) * step, shaft_half_width)
                       for dy in offsets for dx in offsets]
            visible = [color for color in samples if color[3]]
            if visible:
                alpha = round(255 * len(visible) / len(samples))
                rgb = [round(sum(color[channel] for color in visible) / len(visible)) for channel in range(3)]
                pixels.extend((*rgb, alpha))
            else:
                pixels.extend(TRANSPARENT)
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b"")


def main():
    images = [image(size) for size in SIZES]
    directory = bytearray(struct.pack("<HHH", 0, 1, len(images)))
    offset = len(directory) + 16 * len(images)
    for size, png in zip(SIZES, images):
        side = size % 256
        directory.extend(struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset))
        offset += len(png)
    Path(__file__).with_name("icon.ico").write_bytes(directory + b"".join(images))
    Path(__file__).with_name("icon.png").write_bytes(images[SIZES.index(32)])


if __name__ == "__main__":
    main()
