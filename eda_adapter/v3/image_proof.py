"""Offline evidence checks for cold-open EasyEDA sheet and PCB exports."""
from hashlib import sha256
from pathlib import Path
import struct
import zlib

from tools.eda_boundary.release_assets import _decode_rgb


_MIN_WIDTH = {'sheet.png': 2400, 'pcb.png': 1000}


def _chunks(data):
    if not data.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'):
        raise ValueError('missing PNG signature or IHDR')
    view = memoryview(data)
    pos = 8
    while pos + 12 <= len(data):
        length, kind = struct.unpack_from('>I4s', data, pos)
        end = pos + 8 + length
        if end + 4 > len(data) or not kind.isalpha() or not kind[2:3].isupper():
            raise ValueError('invalid PNG chunk')
        if zlib.crc32(view[pos + 4:end]) != struct.unpack_from('>I', data, end)[0]:
            raise ValueError('PNG chunk CRC mismatch')
        if kind == b'IEND':
            if length or end + 4 != len(data):
                raise ValueError('invalid PNG terminator')
            return
        yield kind, view[pos + 8:end]
        pos = end + 4
    raise ValueError('incomplete PNG')


def _rgb_visible(raw, width, height, channels, filters):
    # EasyEDA's Up filter depends only on the same column of the previous row.
    # Thin independent columns before running the shared alpha-aware decoder.
    if set(filters) <= {0, 2}:
        # An odd stride keeps alternating one-pixel lines distinguishable.
        columns = range(0, width, (width // 160) | 1)
        stride = width * channels + 1
        sampled_stride = len(columns) * channels + 1
        sampled = bytearray(sampled_stride * height)
        sampled[::sampled_stride] = filters
        for i, x in enumerate(columns):
            for c in range(channels):
                sampled[1 + i*channels + c::sampled_stride] = raw[1 + x*channels + c::stride]
        raw, width = sampled, len(columns)
    # The complete raster and every filter have already been checked. A
    # nonuniform prefix suffices, but blank top margins require a deeper look.
    if height > 128 and _decode_rgb(raw, width, 128, channels)[0] > 1:
        return True
    return _decode_rgb(raw, width, height, channels)[0] > 1


def _indexed_visible(raw, width, height, bits, palette, alpha):
    # PNG filters operate on packed bytes, before palette and tRNS lookup.
    colors = []
    for i, rgb in enumerate(struct.iter_unpack('BBB', palette)):
        a = alpha[i] if i < len(alpha) else 255
        colors.append(tuple((v*a + 255*(255-a)) // 255 for v in rgb))
    stride = (width*bits + 7) // 8 + 1
    prev = bytes(stride - 1)
    seen = set()
    for y in range(height):
        pos = y * stride
        method, row = raw[pos], bytearray(raw[pos + 1:pos + stride])
        if method:
            for i, residual in enumerate(row):
                left = row[i - 1] if i else 0
                up = prev[i]
                if method == 4:
                    corner = prev[i - 1] if i else 0
                    p = left + up - corner
                    dl, du, dc = abs(p - left), abs(p - up), abs(p - corner)
                    prediction = left if dl <= du and dl <= dc else up if du <= dc else corner
                else:
                    prediction = (0, left, up, (left + up) // 2)[method]
                row[i] = (residual + prediction) & 255
        prev = row
        if bits < 8:
            row = bytes((row[x*bits // 8] >> (8 - bits - x*bits % 8)) & ((1 << bits) - 1)
                        for x in range(width))
        if max(row) >= len(colors):
            raise ValueError('PNG index outside palette')
        if 4 <= y < height - 4:
            seen.update(row[4:-4])
    return len({colors[i] for i in seen}) > 1


def _dimensions(data, minimum):
    chunks = _chunks(data)
    _, header = next(chunks)
    width, height, bits, mode, compression, filtering, interlace = struct.unpack('>IIBBBBB', header)
    if not (minimum <= width <= 10000 and 32 <= height <= 10000 and width*height <= 24_000_000):
        raise ValueError(f'invalid PNG dimensions {width}x{height}, minimum width {minimum}')
    if (compression or filtering or interlace or mode not in (2, 3, 6)
            or bits not in ((1, 2, 4, 8) if mode == 3 else (8,))):
        raise ValueError('unsupported PNG format')

    palette = alpha = b''
    parts = []
    ended = False
    for kind, body in chunks:
        if kind == b'IDAT':
            if ended or (mode == 3 and not palette):
                raise ValueError('invalid PNG IDAT order')
            parts.append(body)
            continue
        ended = bool(parts)
        if kind == b'PLTE':
            if parts or palette or not body or len(body) % 3 or len(body) > 3 * (1 << bits):
                raise ValueError('invalid PNG palette')
            palette = body
        elif kind == b'tRNS':
            if parts or alpha or mode != 3 or not 0 < len(body) <= len(palette) // 3:
                raise ValueError('invalid or unsupported PNG transparency')
            alpha = body
        elif kind[:1].isupper():
            raise ValueError(f'unexpected critical PNG chunk {kind!r}')

    channels = {2: 3, 3: 1, 6: 4}[mode]
    stride = (width * channels * bits + 7) // 8 + 1
    expected = height * stride
    stream = zlib.decompressobj()
    raw = stream.decompress(b''.join(parts), expected + 1)
    if len(raw) != expected or not stream.eof or stream.unused_data:
        raise ValueError('incomplete or excess PNG raster')
    filters = raw[::stride]
    if max(filters) > 4:
        raise ValueError('unknown PNG row filter')
    if mode == 3:
        visible = _indexed_visible(raw, width, height, bits, palette, alpha)
    else:
        visible = _rgb_visible(raw, width, height, channels, filters)
    if not visible:
        raise ValueError('blank PNG interior')
    return width, height


def verify_images(folder: Path, hashes: dict) -> dict:
    """Bind both cold-open receipts to complete, nonblank native PNGs."""
    if not isinstance(hashes, dict) or hashes.keys() != _MIN_WIDTH.keys():
        raise ValueError('expected sheet.png and pcb.png hashes')
    if hashes['sheet.png'] == hashes['pcb.png']:
        raise ValueError('identical sheet and PCB image receipts')
    result = {'ok': True}
    for name, minimum in _MIN_WIDTH.items():
        try:
            data = (folder / name).read_bytes()
            digest = sha256(data).hexdigest()
            if hashes[name] != digest:
                raise ValueError('SHA-256 mismatch')
            width, height = _dimensions(data, minimum)
        except (OSError, ValueError, zlib.error) as exc:
            raise ValueError(f'{name}: {exc}') from exc
        result[name] = {'width': width, 'height': height, 'sha256': digest}
    return result
