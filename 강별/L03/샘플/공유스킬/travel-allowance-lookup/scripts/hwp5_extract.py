import struct, sys, zlib

data = open(sys.argv[1], 'rb').read()
hdr = data[:512]
ss = 1 << struct.unpack('<H', hdr[30:32])[0]
mss = 1 << struct.unpack('<H', hdr[32:34])[0]
nfat = struct.unpack('<I', hdr[44:48])[0]
dirstart = struct.unpack('<I', hdr[48:52])[0]
cutoff = struct.unpack('<I', hdr[56:60])[0]
minifatstart = struct.unpack('<I', hdr[60:64])[0]
difstart = struct.unpack('<I', hdr[68:72])[0]
ndif = struct.unpack('<I', hdr[72:76])[0]
difat = list(struct.unpack('<109I', hdr[76:512]))
sec = lambda n: data[(n + 1) * ss:(n + 2) * ss]
d = difstart
for _ in range(ndif):
    s = sec(d)
    v = struct.unpack('<%dI' % (ss // 4), s)
    difat += v[:-1]
    d = v[-1]
fat = []
for f in difat[:nfat]:
    fat += struct.unpack('<%dI' % (ss // 4), sec(f))

def chain(start):
    out = []
    while start < 0xFFFFFFF0:
        out.append(start)
        start = fat[start]
    return out

def read_stream(start, size=None):
    b = b''.join(sec(n) for n in chain(start))
    return b[:size] if size is not None else b

dirdata = read_stream(dirstart)
entries = []
for i in range(len(dirdata) // 128):
    e = dirdata[i * 128:(i + 1) * 128]
    nl = struct.unpack('<H', e[64:66])[0]
    name = e[:max(nl - 2, 0)].decode('utf-16le')
    typ = e[66]
    left, right, child = struct.unpack('<III', e[68:80])
    start = struct.unpack('<I', e[116:120])[0]
    size = struct.unpack('<Q', e[120:128])[0]
    entries.append(dict(name=name, typ=typ, left=left, right=right, child=child, start=start, size=size))
root = entries[0]
ministream = read_stream(root['start'])
minifat = []
if minifatstart < 0xFFFFFFF0:
    mf = read_stream(minifatstart)
    minifat = list(struct.unpack('<%dI' % (len(mf) // 4), mf))

def read_mini(start, size):
    out = b''
    while start < 0xFFFFFFF0:
        out += ministream[start * mss:(start + 1) * mss]
        start = minifat[start]
    return out[:size]

def get(e):
    if e['size'] < cutoff:
        return read_mini(e['start'], e['size'])
    return read_stream(e['start'], e['size'])

def walk(idx, path, res):
    if idx == 0xFFFFFFFF:
        return
    e = entries[idx]
    walk(e['left'], path, res)
    p = path + '/' + e['name']
    res[p] = e
    if e['typ'] == 1:
        walk(e['child'], p, res)
    walk(e['right'], path, res)

res = {}
walk(root['child'], '', res)
fh = get(res['/FileHeader'])
compressed = bool(struct.unpack('<I', fh[36:40])[0] & 1)
secs = sorted(k for k in res if k.startswith('/BodyText/Section'))
lines = []
for k in secs:
    b = get(res[k])
    if compressed:
        b = zlib.decompress(b, -15)
    pos = 0
    while pos < len(b):
        h = struct.unpack('<I', b[pos:pos + 4])[0]
        tag = h & 0x3FF
        lvl = (h >> 10) & 0x3FF
        sz = h >> 20
        pos += 4
        if sz == 0xFFF:
            sz = struct.unpack('<I', b[pos:pos + 4])[0]
            pos += 4
        body = b[pos:pos + sz]
        pos += sz
        if tag == 67:
            out = ''
            i = 0
            while i < len(body):
                c = struct.unpack('<H', body[i:i + 2])[0]
                if c < 32:
                    if c in (1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 14, 15, 16, 17, 18, 21, 22, 23):
                        i += 16
                        continue
                    if c == 10 or c == 13:
                        out += '\n'
                    i += 2
                    continue
                out += chr(c)
                i += 2
            lines.append(out)
sys.stdout.reconfigure(encoding='utf-8')
open(sys.argv[2], 'w', encoding='utf-8').write('\n'.join(lines))
print(len(lines), 'paragraphs')
