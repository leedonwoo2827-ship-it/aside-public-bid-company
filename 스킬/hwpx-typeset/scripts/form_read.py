"""양식 읽기 — hwpx(제안요청서·회사 양식)에서 글자 서식·문단 서식·쪽 설정과 '작성 지침' 문장을 뽑아 서식 프로필로 만든다.

    python -X utf8 tools/proposal/form_read.py 양식.hwpx -o 서식프로필.json [--md 서식프로필.md]

프로필에 담는 것
  page      쪽 크기·여백(mm) — 양식 첫 구역 기준
  styles    스타일마다: 글꼴·크기(pt)·굵게·색 / 정렬·줄간격(%)·왼쪽 여백(mm)·문단 위아래(pt) / 문서에서 쓰인 횟수
  guide     본문 속 작성 지침 문장(줄간격·여백·글자 크기·분류기호·쪽 번호·표지·분량·표현 규칙)
  typeset   조판기(html2hwpx.py)에 그대로 넘길 값 — 지침 문장이 있으면 지침이 먼저, 없으면 양식 스타일에서
"""
import argparse
import json
import re
import zipfile

U = 7200 / 25.4          # HWPUNIT per mm


def mm(v):
    return round(int(v) / U, 1)


def read(path):
    z = zipfile.ZipFile(path)
    h = z.read('Contents/header.xml').decode('utf-8')
    secs = sorted(n for n in z.namelist() if re.match(r'Contents/section\d+\.xml$', n))
    body = ''.join(z.read(n).decode('utf-8') for n in secs)

    # 글꼴(한글 글꼴 목록)
    hang = re.search(r'<hh:fontface lang="HANGUL".*?</hh:fontface>', h, re.S)
    faces = dict(re.findall(r'<hh:font id="(\d+)" face="([^"]*)"', hang.group(0))) if hang else {}

    chars = {}
    for m in re.finditer(r'<hh:charPr id="(\d+)"([^>]*)>(.*?)</hh:charPr>', h, re.S):
        cid, attrs, inner = m.groups()
        fr = re.search(r'<hh:fontRef hangul="(\d+)"', inner)
        chars[cid] = {
            'size_pt': int(re.search(r'height="(\d+)"', attrs).group(1)) / 100,
            'bold': '<hh:bold/>' in inner,
            'color': (re.search(r'textColor="([^"]*)"', attrs) or [None, None])[1],
            'font': faces.get(fr.group(1)) if fr else None,
        }
    paras = {}
    for m in re.finditer(r'<hh:paraPr id="(\d+)"[^>]*>(.*?)</hh:paraPr>', h, re.S):
        pid, inner = m.groups()
        case = re.search(r'<hp:case.*?</hp:case>', inner, re.S)
        blk = case.group(0) if case else inner

        def val(tag):
            v = re.search(rf'<hc:{tag} value="(-?\d+)"', blk)
            return int(v.group(1)) if v else 0
        ls = re.search(r'<hh:lineSpacing type="(\w+)" value="(\d+)"', blk)
        paras[pid] = {
            'align': (re.search(r'<hh:align horizontal="(\w+)"', inner) or [None, None])[1],
            'line_spacing': f'{ls.group(2)}%' if ls and ls.group(1) == 'PERCENT' else (ls.group(2) if ls else None),
            'left_mm': mm(val('left')), 'indent_mm': mm(val('intent')),
            'before_pt': val('prev') / 100, 'after_pt': val('next') / 100,
        }
    used = {}
    for sid in re.findall(r'<hp:p [^>]*styleIDRef="(\d+)"', body):
        used[sid] = used.get(sid, 0) + 1
    styles = []
    for m in re.finditer(r'<hh:style id="(\d+)" type="PARA" name="([^"]*)"[^>]*paraPrIDRef="(\d+)" charPrIDRef="(\d+)"', h):
        sid, name, pid, cid = m.groups()
        styles.append({'id': int(sid), 'name': name, 'used': used.get(sid, 0),
                       'char': chars.get(cid, {}), 'para': paras.get(pid, {})})

    pg = re.search(r'<hp:pagePr [^>]*width="(\d+)" height="(\d+)"[^>]*>\s*<hp:margin header="(\d+)" footer="(\d+)" gutter="\d+" '
                   r'left="(\d+)" right="(\d+)" top="(\d+)" bottom="(\d+)"', body)
    page = None
    if pg:
        w, hh, hd, ft, l, r, t, b = pg.groups()
        page = {'width_mm': mm(w), 'height_mm': mm(hh), 'margin_mm': {'left': mm(l), 'right': mm(r), 'top': mm(t), 'bottom': mm(b),
                                                                      'header': mm(hd), 'footer': mm(ft)}}

    # 본문 속 작성 지침 문장
    texts = []
    for p in re.findall(r'<hp:p\b.*?</hp:p>', body, re.S):
        t = ''.join(re.findall(r'<hp:t>([^<]*)</hp:t>', p)).strip()
        if t:
            texts.append(re.sub(r'\s+', ' ', t))
    keys = r'줄\s*간격|여백|point|포인트|\bpt\b|글자\s*크기|글꼴|폰트|분류기호|대\s*분\s*류|세부항목|쪽\s*번호|겉표지|표지|쪽 이내|매 이내|애매|약어|PDF'
    guide = [t for t in texts if re.search(keys, t, re.I) and len(t) < 300]
    return {'source': path, 'page': page, 'styles': styles, 'guide': guide}


def derive(prof):
    """지침 문장 → 조판 값. 지침에 없는 값은 양식에서 가장 많이 쓰인 본문 스타일로."""
    g = '\n'.join(prof['guide'])
    ts = {'page': '210x297', 'pagenum': False, 'limit_pages': None, 'sizes': {}, 'line_spacing': None, 'margin': None,
          'numbering': None, 'rules': []}
    if prof['page']:
        p = prof['page']
        ts['page'] = f"{round(p['width_mm'])}x{round(p['height_mm'])}"
        m = p['margin_mm']
        ts['margin'] = [m['left'], m['right'], m['top'], m['bottom']]
    m = re.search(r'줄\s*간격\s*(\d+)\s*%', g)
    if m:
        ts['line_spacing'] = int(m.group(1))
    m = re.search(r'좌우\s*여백\s*(\d+)\s*㎜|좌우\s*여백\s*(\d+)\s*mm', g)
    m2 = re.search(r'상하\s*여백[^\d]*(\d+)\s*(?:㎜|mm)?\s*,\s*(\d+)\s*(?:㎜|mm)', g)
    if m and m2:
        lr = int(m.group(1) or m.group(2))
        ts['margin'] = [lr, lr, int(m2.group(1)), int(m2.group(2))]
    big = re.search(r'대\s*분\s*류\s*:\s*([^\(]*)\((\d+)\s*point\s*(굵게)?', g)
    mid = re.search(r'세부항목\s*:\s*([^\(]*)\((\d+)\s*point\s*(굵게)?', g)
    con = re.search(r'내\s*용\s*:\s*([^\(]*)\((\d+)\s*point\s*(굵게)?', g)
    if big:
        ts['sizes']['h1'] = big.group(2) + ('b' if big.group(3) else '')
    if mid:
        ts['sizes']['h2'] = mid.group(2) + ('b' if mid.group(3) else '')
    if con:
        for k in ('h3', 'h4', 'normal'):
            ts['sizes'][k] = con.group(2) + ('b' if con.group(3) else '')
        ts['sizes']['bold'] = con.group(2) + 'b'
    if big or mid or con:
        ts['numbering'] = {'h1': (big.group(1).strip() if big else ''), 'h2': (mid.group(1).strip() if mid else ''),
                           'content': (con.group(1).strip() if con else '')}
    if re.search(r'쪽\s*번호', g):
        ts['pagenum'] = True
        ts['rules'].append('쪽 번호: ' + ('하단 중앙' if re.search(r'하단\s*중앙|아래\s*가운데', g) else '지침 확인'))
    m = re.search(r'(\d+)\s*쪽\s*이내', g)
    if m:
        ts['limit_pages'] = int(m.group(1))
    if re.search(r'애매', g):
        ts['rules'].append('애매한 표현 금지: "~할 수 있다", "~를 고려한다" 등')
    if re.search(r'약어', g):
        ts['rules'].append('영문 약어: 처음 쓸 때 "약어(원어, 한글)"')
    if re.search(r'겉표지|표지', g):
        ts['rules'].append('겉표지: 지침의 서식(예: 별지 제1호)대로')
    # 지침에 없으면 양식의 본문 스타일 크기
    if 'normal' not in ts['sizes']:
        body = max((s for s in prof['styles'] if '본문' in s['name'] or s['name'] == '바탕글'), key=lambda s: s['used'], default=None)
        if body and body['char'].get('size_pt'):
            ts['sizes']['normal'] = f"{body['char']['size_pt']:g}"
    return ts


def to_md(prof):
    t = prof['typeset']
    out = [f"# 서식 프로필: {prof['source'].split('/')[-1].split(chr(92))[-1]}", '',
           '## 조판에 쓸 값', '', '| 항목 | 값 |', '|---|---|',
           f"| 쪽 | {t['page']} mm |", f"| 여백(좌·우·위·아래) | {t['margin']} mm |",
           f"| 줄 간격 | {t['line_spacing'] or '양식 그대로'}% |", f"| 글자 크기 | {t['sizes']} |",
           f"| 번호 체계 | {t['numbering']} |", f"| 쪽 번호 | {t['pagenum']} |", f"| 쪽수 한도 | {t['limit_pages']} |", '',
           '## 지켜야 할 규칙', ''] + [f'- {r}' for r in t['rules']] + ['', '## 문서 속 작성 지침 문장 (원문)', ''] + \
          [f'- {g}' for g in prof['guide']] + ['', '## 양식 스타일 (문서에서 쓰인 것)', '',
           '| 스타일 | 쓰인 수 | 글꼴 | 크기 | 굵게 | 정렬 | 줄간격 | 왼쪽 여백 |', '|---|---|---|---|---|---|---|---|']
    for s in sorted(prof['styles'], key=lambda s: -s['used']):
        if s['used']:
            c, p = s['char'], s['para']
            out.append(f"| {s['name']} | {s['used']} | {c.get('font')} | {c.get('size_pt')} | {'예' if c.get('bold') else ''} | "
                       f"{p.get('align')} | {p.get('line_spacing')} | {p.get('left_mm')} |")
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('hwpx')
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('--md')
    a = ap.parse_args()
    prof = read(a.hwpx)
    prof['typeset'] = derive(prof)
    json.dump(prof, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.md:
        open(a.md, 'w', encoding='utf-8').write(to_md(prof))
    print(json.dumps(prof['typeset'], ensure_ascii=False))
