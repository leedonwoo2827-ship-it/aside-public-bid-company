"""서식 프로필대로 제안서를 조판하고 지침을 검사한다 (원고 md → 제출본 HTML → hwpx → 한글로 앉혀 쪽수·PDF → 검사).

    python -X utf8 tools/proposal/typeset.py 초안.md --profile 서식프로필.json -o 결과폴더 --name 기술제안서Ⅰ_본문 \
        --project "용역명" --no "공고번호" --org "제안사명" --date "2026. 12."

서식 프로필은 form_read.py 가 양식 hwpx 에서 만든다. 한글이 없는 PC 는 --no-hwp (쪽수·PDF 없이 hwpx 까지).
결과: <name>.html · <name>.hwpx · <name>.pdf · <name>_검사.md
"""
import argparse
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import md2proposal_html  # noqa: E402

_h = os.path.join(HERE, 'html2hwpx.py')            # 스킬 묶음에서는 같은 폴더, 제작 저장소에서는 한 단계 위
spec = importlib.util.spec_from_file_location('html2hwpx', _h if os.path.exists(_h) else os.path.join(HERE, '..', 'html2hwpx.py'))
h2h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h2h)

VAGUE = r'할 수 있[다음]|할 수 있도록 하|고려한다|고려함|고려하여 진행|검토할 예정|노력한다|노력하겠|가능할 것|예정이다'


def checks(md_text, html_text, pages, limit, rules):
    # 표 칸·문단을 줄로 나눠 읽는다(칸을 이어 붙이면 칸 맨 앞 약어를 잘못 잡는다). 표지는 약어 검사에서 뺀다.
    body = re.sub(r'</(td|th|p|h\d|li|tr)>', chr(10), html_text)
    body = re.sub(r'<[^>]+>', '', body)
    parts = re.split(r'\n(?=[ⅠⅡⅢⅣ]\.|조견표)', body, maxsplit=1)
    main_body = parts[1] if len(parts) > 1 else body
    out = []
    if pages is not None:
        out.append(('쪽수', f'{pages}쪽' + (f' / 한도 {limit}쪽' if limit else ''), '문제' if limit and pages > limit else '통과'))
    vague = [ln.strip() for ln in body.splitlines() if re.search(VAGUE, ln)]
    out.append(('애매한 표현', f'{len(vague)}곳', '고칠 것' if vague else '통과'))
    todo = body.count('[보완필요')
    out.append(('[보완필요]', f'{todo}곳', '제출 전 채울 것' if todo else '통과'))
    seen, bad = set(), []
    for m in re.finditer(r'(?<![A-Za-z-])[A-Z][A-Z0-9]{1,}(?![A-Za-z-])', main_body):   # AS-IS·TO-BE 같은 붙임표 용어는 뺀다
        a = m.group(0)
        if a in seen:
            continue
        seen.add(a)
        before = main_body[max(0, m.start() - 2):m.start()]
        if re.match(r'\s*\(', main_body[m.end():m.end() + 3]) or before.endswith('('):   # 약어(원어) 또는 원어(약어)
            continue
        bad.append(a)
    out.append(('영문 약어 첫 표기', f'풀이 없는 약어 {len(bad)}개', '고칠 것' if bad else '통과'))
    return out, vague, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('md')
    ap.add_argument('--profile', required=True)
    ap.add_argument('-o', '--outdir', required=True)
    ap.add_argument('--name', default='기술제안서Ⅰ_본문')
    ap.add_argument('--mode', choices=['제출', '검토'], default='제출')
    ap.add_argument('--project', default='')
    ap.add_argument('--no', default='')
    ap.add_argument('--org', default='')
    ap.add_argument('--date', default='')
    ap.add_argument('--font', default='맑은 고딕')
    ap.add_argument('--cell', default='10.5', help='표 글자 크기(pt). 지침에 없으면 이 값')
    ap.add_argument('--no-hwp', action='store_true')
    a = ap.parse_args()

    prof = json.load(open(a.profile, encoding='utf-8'))
    ts = prof['typeset']
    os.makedirs(a.outdir, exist_ok=True)
    base = os.path.join(a.outdir, a.name)

    md_text = open(a.md, encoding='utf-8').read()
    cover = dict(project=a.project, no=a.no, org=a.org, date=a.date) if a.project else None
    html_text = md2proposal_html.convert(md_text, a.mode, cover)
    open(base + '.html', 'w', encoding='utf-8').write(html_text)

    sizes = dict(ts.get('sizes') or {})
    sizes.setdefault('cell', a.cell)
    sizes.setdefault('cellb', a.cell + 'b')
    if ts.get('line_spacing'):
        b = h2h.PARA['body']
        h2h.PARA['body'] = (b[0], b[1], b[2], b[3], ts['line_spacing'])
        i = h2h.PARA['indent']
        h2h.PARA['indent'] = (i[0], i[1], i[2], i[3], ts['line_spacing'])
    page = tuple(float(x) for x in ts['page'].split('x'))
    margin = tuple(ts['margin']) if ts.get('margin') else 15.0
    r = h2h.convert(base + ".html", base + ".hwpx", page=page, margin_mm=margin, font=a.font, style_names=h2h.PROPOSAL_STYLES,
                    pagenum=bool(ts.get('pagenum')), sizes=sizes, head=a.name)

    pages = pdf = None
    if not a.no_hwp:
        import hwp_finish
        fr = hwp_finish.finish(base + '.hwpx')
        pages, pdf = fr['pages'], fr['pdf']

    rows, vague, bad = checks(md_text, html_text, pages, ts.get('limit_pages'), ts.get('rules', []))
    rep = [f'# 조판 검사: {a.name}', '', f'- 양식: {os.path.basename(prof["source"])}',
           f'- 적용: 쪽 {ts["page"]}mm, 여백 {ts.get("margin")}mm, 줄간격 {ts.get("line_spacing")}%, 글자 {sizes}, 쪽 번호 {ts.get("pagenum")}',
           f'- 결과: {os.path.basename(base)}.hwpx' + (f', PDF {os.path.basename(pdf)}' if pdf else ''), '',
           '| 검사 | 결과 | 판정 |', '|---|---|---|'] + [f'| {k} | {v} | {j} |' for k, v, j in rows]
    rep += ['', '## 지침 규칙', ''] + [f'- {x}' for x in ts.get('rules', [])]
    if vague:
        rep += ['', '## 애매한 표현 (고칠 문장)', ''] + [f'- {v[:160]}' for v in vague]
    if bad:
        rep += ['', '## 처음 나올 때 풀이가 없는 영문 약어', '', ', '.join(bad)]
    open(base + '_검사.md', 'w', encoding='utf-8').write('\n'.join(rep) + '\n')
    print(json.dumps({'hwpx': base + '.hwpx', 'pdf': pdf, 'pages': pages, 'paragraphs': r.get('paragraphs') if isinstance(r, dict) else None,
                      'checks': rows}, ensure_ascii=False))


if __name__ == '__main__':
    main()
