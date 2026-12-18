#!/usr/bin/env python3
"""HWP 5.0(OLE) 본문 글자를 표준 라이브러리만으로 뽑는다. 사용: python -X utf8 hwp5_extract.py in.hwp out.txt"""
import struct, sys, zlib

def read_ole(data):
    assert data[:4] == b'\xD0\xCF\x11\xE0', 'not OLE/HWP5'
    ssz = 1 << struct.unpack_from('<H', data, 30)[0]
    msz = 1 << struct.unpack_from('<H', data, 32)[0]
    nfat, dirstart, _, cutoff, minifat_start, nminifat, difat_start, ndifat = struct.unpack_from('<IIIIIIII', data, 44)
    difat = list(struct.unpack_from('<109I', data, 76))
    d = difat_start
    for _ in range(ndifat):
        off = (d + 1) * ssz
        vals = struct.unpack_from('<%dI' % (ssz // 4), data, off)
        difat += vals[:-1]
        d = vals[-1]
    fat = []
    for s in difat:
        if s >= 0xFFFFFFFA: continue
        off = (s + 1) * ssz
        fat += struct.unpack_from('<%dI' % (ssz // 4), data, off)
    def chain(start, table):
        out = []
        s = start
        seen = 0
        while s < 0xFFFFFFFA and seen < 10_000_000:
            out.append(s); s = table[s]; seen += 1
        return out
    def read_chain(start):
        return b''.join(data[(s + 1) * ssz:(s + 2) * ssz] for s in chain(start, fat))
    dirdata = read_chain(dirstart)
    entries = []
    for i in range(len(dirdata) // 128):
        e = dirdata[i * 128:(i + 1) * 128]
        nl = struct.unpack_from('<H', e, 64)[0]
        name = e[:max(nl - 2, 0)].decode('utf-16le', 'ignore')
        typ = e[66]
        left, right, child = struct.unpack_from('<III', e, 68)
        start = struct.unpack_from('<I', e, 116)[0]
        size = struct.unpack_from('<Q', e, 120)[0] & 0xFFFFFFFF
        entries.append(dict(name=name, type=typ, left=left, right=right, child=child, start=start, size=size))
    root = entries[0]
    ministream = read_chain(root['start'])
    minifat = []
    if nminifat:
        mf = read_chain(minifat_start)
        minifat = list(struct.unpack('<%dI' % (len(mf) // 4), mf))
    def stream(e):
        if e['size'] < cutoff:
            return b''.join(ministream[s * msz:(s + 1) * msz] for s in chain(e['start'], minifat))[:e['size']]
        return read_chain(e['start'])[:e['size']]
    # walk tree to get paths
    paths = {}
    def walk(idx, prefix):
        if idx == 0xFFFFFFFF or idx >= len(entries): return
        e = entries[idx]
        walk(e['left'], prefix)
        p = prefix + '/' + e['name']
        paths[p] = e
        if e['type'] == 1: walk(e['child'], p)
        walk(e['right'], prefix)
    walk(root['child'], '')
    return paths, stream

def para_texts(rec):
    pos = 0; out = []
    while pos + 4 <= len(rec):
        h = struct.unpack_from('<I', rec, pos)[0]; pos += 4
        tag = h & 0x3FF; lvl = (h >> 10) & 0x3FF; sz = h >> 20
        if sz == 0xFFFFF:
            sz = struct.unpack_from('<I', rec, pos)[0]; pos += 4
        body = rec[pos:pos + sz]; pos += sz
        if tag == 67:  # PARA_TEXT
            s = []; i = 0
            while i + 2 <= len(body):
                c = struct.unpack_from('<H', body, i)[0]
                if c < 32:
                    if c in (1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23):
                        i += 16 if c not in (9,) else 16
                        if c == 9: s.append('\t')
                        continue
                    if c == 10 or c == 13: s.append('\n')
                    elif c == 24: s.append('-')
                    elif c == 30 or c == 31: s.append(' ')
                    i += 2; continue
                s.append(chr(c)); i += 2
            out.append(''.join(s))
        elif tag == 66:  # PARA_HEADER -> new paragraph marker
            out.append('\n@@P@@')
    return out

def main(src, dst):
    data = open(src, 'rb').read()
    paths, stream = read_ole(data)
    hdr = stream(paths['/FileHeader'])
    flags = struct.unpack_from('<I', hdr, 36)[0]
    compressed = flags & 1
    encrypted = flags & 2
    if encrypted: raise SystemExit('encrypted')
    secs = sorted([p for p in paths if p.startswith('/BodyText/Section')], key=lambda p: int(p.replace('/BodyText/Section', '')))
    lines = []
    for p in secs:
        raw = stream(paths[p])
        if compressed: raw = zlib.decompress(raw, -15)
        txt = ''.join(para_texts(raw))
        for ln in txt.split('@@P@@'):
            ln = ln.strip('\n')
            if ln.strip(): lines.append(ln.replace('\n', ' '))
    open(dst, 'w', encoding='utf-8', errors='replace').write('\n'.join(lines))
    print('ok', len(lines), 'lines')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
