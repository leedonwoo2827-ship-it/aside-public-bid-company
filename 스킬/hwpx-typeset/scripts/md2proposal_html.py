"""제안서 초안(md) → 제출용 HTML (협력단 위계 기호 + 표지). 그다음 html2hwpx.py(B 변환기)로 hwpx 를 굽는다.

    python -X utf8 tools/proposal/md2proposal_html.py 초안.md -o 제출본.html --mode 제출 \
        --title "기술제안서" --project "용역명" --no "R26BK01873154" --org "새솔ODA파트너스" --date "2026. 12."

위계 (제안요청서 '제안서 작성방법' 권고: 대분류 Ⅰ. 16pt 굵게 / 세부항목 1. 13pt 굵게 / 내용 1-1, 1-1-1 13pt)
    ## Ⅰ. 장     → h1 "Ⅰ. 제목"          (장마다 새 쪽)
    ### 1. 절    → h2 "1. 제목"
    #### 1-1.    → h3 "1-1. 제목"         (원고의 번호는 떼고 다시 매긴다)
    #####        → h4 "1-1-1. 제목"
    내용 글머리(협력단 관례) 1단 → ○   2단 → -   3단 → ·    번호 목록 → 1) 2) …
모드
    제출: 맨 앞 대표확인·작성 메모, 인용 블록(>), '출처'·'분량 배분'·'구성 안내' 장을 뺀다. [보완필요] 는 굵게 남긴다(제출 전 채울 것).
    검토: 모두 남기고 [보완필요] 를 굵게.
"""
import argparse
import html
import re

ROMAN = 'Ⅰ Ⅱ Ⅲ Ⅳ Ⅴ Ⅵ Ⅶ Ⅷ Ⅸ Ⅹ'.split()
GANA = '가 나 다 라 마 바 사 아 자 차 카 타 파 하'.split()
DROP_SECTIONS = ('출처', '분량 배분', '구성 안내')
BULLET = ['○ ', '- ', '· ']


def inline(t):
    t = html.escape(t.strip(), quote=False)
    t = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t)
    t = re.sub(r'`(.+?)`', r'\1', t)
    t = re.sub(r'(\[보완필요[^\]]*\])', r'<b>\1</b>', t)
    return t


def strip_num(h):
    """원고 제목 앞 번호(Ⅰ. / 1. / 1-1. / 가. / (1))를 뗀다."""
    return re.sub(r'^\s*(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+\.|\d+(?:[-.]\d+)*\.?|[가-하]\.|\(\d+\))\s*', '', h).strip()


def convert(md, mode='제출', cover=None):
    lines = md.splitlines()
    if mode == '제출':  # 첫 '# ' 제목 앞(대표확인·작성 메모)은 버린다
        for k, ln in enumerate(lines):
            if ln.startswith('# '):
                lines = lines[k:]
                break
    out, cnt = [], [0, 0, 0, 0]
    skip = False
    i = 0
    if cover:   # 제안요청서 [별지 제1호] 표지: 제목 40pt · 용역명 20pt · 연월 24pt · 제안사명 18pt, 가운데
        gap = lambda n: out.extend(['<p class="blank"></p>'] * n)
        gap(5)
        out.append(f'<p class="cov40">{inline(cover.get("cover_title", "기 술 제 안 서"))}</p>')
        gap(3)
        out.append(f'<p class="cov20">{inline(cover["project"])}</p>')
        gap(9)
        out.append(f'<p class="cov24">{inline(cover.get("date", ""))}</p>')
        gap(2)
        out.append(f'<p class="cov18">{inline(cover.get("org", ""))}</p>')
    while i < len(lines):
        ln = lines[i]
        m = re.match(r'^(#{1,5})\s+(.*)', ln)
        if m:
            lv, title = len(m.group(1)), m.group(2).strip()
            if lv == 1:      # 문서 제목은 표지가 대신한다(제출본은 제목 아래 개요 줄도 뺀다)
                i += 1
                if mode == '제출' and cover:
                    while i < len(lines) and not lines[i].startswith('## '):
                        i += 1
                continue
            if lv == 2:
                skip = mode == '제출' and any(d in title for d in DROP_SECTIONS)
                if skip:
                    i += 1
                    continue
                roman = re.match(r'^([ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+)\.', title)
                brk = ' style="break-before:page"' if out else ''   # 표지·앞글이 없으면 첫 장은 첫 쪽에서 시작
                if roman:
                    cnt = [ROMAN.index(roman.group(1)) + 1, 0, 0, 0]
                    out.append(f'<h1{brk}>{roman.group(1)}. {inline(strip_num(title))}</h1>')
                else:        # 조견표·목차처럼 번호 없는 장
                    cnt[1:] = [0, 0, 0]
                    out.append(f'<h1{brk}>{inline(title)}</h1>')
            elif skip:
                pass
            elif lv == 3:
                cnt[1] += 1
                cnt[2] = cnt[3] = 0
                out.append(f'<h2>{cnt[1]}. {inline(strip_num(title))}</h2>')
            elif lv == 4:
                cnt[2] += 1
                cnt[3] = 0
                out.append(f'<h3>{cnt[1]}-{cnt[2]}. {inline(strip_num(title))}</h3>')
            else:
                cnt[3] += 1
                out.append(f'<h4>{cnt[1]}-{cnt[2]}-{cnt[3]}. {inline(strip_num(title))}</h4>')
            i += 1
            continue
        if skip:
            i += 1
            continue
        if ln.startswith('>'):
            if mode == '제출':
                i += 1
                continue
            ln = ln.lstrip('> ')
        # 표
        if ln.strip().startswith('|') and i + 1 < len(lines) and re.match(r'^\s*>?\s*\|[\s:\-|]+\|\s*$', lines[i + 1]):
            cells = lambda s: [c.strip() for c in s.strip().lstrip('>').strip().strip('|').split('|')]
            hdr = cells(ln)
            out.append('<table><tr>' + ''.join(f'<th>{inline(c)}</th>' for c in hdr) + '</tr>')
            i += 2
            while i < len(lines) and lines[i].lstrip('> ').strip().startswith('|'):
                r = (cells(lines[i]) + [''] * len(hdr))[:len(hdr)]
                out.append('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>')
                i += 1
            out.append('</table>')
            continue
        # 목록
        m = re.match(r'^(\s*)([-*+]|\d+[.)])\s+(.*)', ln)
        if m and m.group(3).strip():
            depth = min(len(m.group(1).replace('\t', '  ')) // 2, 2)
            if m.group(2)[0].isdigit():
                mark = re.sub(r'[.)]', '', m.group(2)) + ') '
            else:
                mark = BULLET[depth]
            pad = '&nbsp;&nbsp;' * depth
            out.append(f'<p>{pad}{mark}{inline(m.group(3))}</p>')
            i += 1
            continue
        if ln.strip() and not re.match(r'^-{3,}$', ln.strip()):
            out.append(f'<p>{inline(ln)}</p>')
        i += 1
    head = html.escape(cover.get('title', '기술제안서') if cover else '기술제안서')
    return f'<html><head><meta charset="utf-8"><title>{head}</title></head><body>\n' + '\n'.join(out) + '\n</body></html>'


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('md')
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('--mode', choices=['제출', '검토'], default='제출')
    ap.add_argument('--title', default='기술제안서')
    ap.add_argument('--project', default='')
    ap.add_argument('--no', default='')
    ap.add_argument('--org', default='')
    ap.add_argument('--date', default='')
    a = ap.parse_args()
    cov = dict(title=a.title, project=a.project, no=a.no, org=a.org, date=a.date) if a.project else None
    s = convert(open(a.md, encoding='utf-8').read(), a.mode, cov)
    open(a.out, 'w', encoding='utf-8').write(s)
    print('보완필요', s.count('[보완필요'), '· 장', s.count('<h1'), '· 표', s.count('<table'))
