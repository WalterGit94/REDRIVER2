#!/usr/bin/env python3
from pathlib import Path
import argparse, hashlib, struct

LEVELS = {
    'CHICAGO': (1, {'JEANS1': 13, 'ARM1': 14, 'CHEST1': 17, 'FOREARM1': 19, 'LOWHEAD': 20}),
    'HAVANA':  (10, {'CHEST1': 9, 'ARM1': 14, 'FOREARM1': 15, 'LOWHEAD': 16, 'JEANS1': 21}),
    'RIO':     (55, {'CHEST1': 11, 'FOREARM1': 23, 'JEANS1': 24, 'ARM1': 25, 'LOWHEAD': 30}),
    'VEGAS':   (41, {'ARM1': 5, 'LOWHEAD': 12, 'CHEST1': 16, 'FOREARM1': 23, 'JEANS1': 26}),
}
SCHEMES = {'CHEST1': 'chest', 'JEANS1': 'jeans', 'ARM1': 'leather', 'FOREARM1': 'leather'}

def rgb555_to_rgb(v):
    return ((v & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31,
            ((v >> 10) & 31) * 255 // 31, 255 if v & 0x8000 else 0)

def rgb_to_rgb555(rgb, semi=False):
    r, g, b = rgb
    return ((round(r * 31 / 255) & 31) | ((round(g * 31 / 255) & 31) << 5) |
            ((round(b * 31 / 255) & 31) << 10) | (0x8000 if semi else 0))

def recolor_clut(clut, scheme):
    out = []
    for v in struct.unpack('<16H', clut):
        r, g, b, alpha = rgb555_to_rgb(v)
        lum = (0.2126*r + 0.7152*g + 0.0722*b) / 255.0
        if scheme == 'chest':
            if lum < .18: c = (16, 24, 52)
            elif lum < .34: c = (28, 54, 112)
            elif lum < .52: c = (42, 86, 166)
            elif lum < .70: c = (74, 126, 210)
            else: c = (150, 190, 238)
            if r > b * 1.18 and r > g * 1.08 and lum > .25:
                c = (116, 66, 20) if lum < .45 else (196, 126, 28) if lum < .70 else (245, 204, 78)
        elif scheme == 'jeans':
            c = (20, 26, 42) if lum < .22 else (30, 55, 95) if lum < .45 else (47, 91, 150) if lum < .68 else (103, 145, 195)
        elif scheme == 'leather':
            c = (31, 15, 10) if lum < .20 else (83, 39, 18) if lum < .42 else (148, 78, 29) if lum < .65 else (213, 143, 54)
        else:
            c = (r, g, b)
        out.append(rgb_to_rgb555(c, bool(alpha)))
    return struct.pack('<16H', *out)

def find_lump(data, tpage, texids):
    for h in range(0, len(data) - 8, 4):
        typ, size = struct.unpack_from('<II', data, h)
        if typ != 25 or size < 100 or h + 8 + size > len(data): continue
        start, end = h + 8, h + 8 + size
        total = struct.unpack_from('<I', data, start)[0]
        off, found = start + 4, []
        for _ in range(total + 1):
            if off + 16 > end: break
            pal, tex, tp, clut = struct.unpack_from('<4i', data, off)
            if pal == -1: break
            if tp == tpage and tex in texids and pal == 4: found.append((off, tex, clut))
            off += 16 + (32 if clut == -1 else 0)
        if len(found) == len(texids): return h, size, found
    raise RuntimeError(f'no complete LUMP_PALLET for tpage {tpage}')

def patch(src, dst, city):
    tpage, mapping = LEVELS[city]
    data = bytearray(src.read_bytes())
    lump, size, entries = find_lump(data, tpage, set(mapping.values()))
    changed = []
    for off, tex, clut_num in entries:
        name = next(k for k, v in mapping.items() if v == tex)
        if name not in SCHEMES: continue
        if clut_num != -1: raise RuntimeError(f'{city}/{name}: shared CLUT refused')
        old = bytes(data[off+16:off+48])
        data[off+16:off+48] = recolor_clut(old, SCHEMES[name])
        changed.append((name, off + 16, hashlib.sha256(old).hexdigest()[:12], hashlib.sha256(data[off+16:off+48]).hexdigest()[:12]))
    dst.write_bytes(data)
    if dst.stat().st_size != src.stat().st_size: raise RuntimeError(f'{city}: size changed')
    print(f'{city}: lump={lump} size={size} changed={changed}')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input-dir', type=Path, required=True)
    ap.add_argument('--output-dir', type=Path, required=True)
    args = ap.parse_args(); args.output_dir.mkdir(parents=True, exist_ok=True)
    for city in LEVELS: patch(args.input_dir / f'{city}.LEV', args.output_dir / f'{city}.LEV', city)

if __name__ == '__main__': main()
