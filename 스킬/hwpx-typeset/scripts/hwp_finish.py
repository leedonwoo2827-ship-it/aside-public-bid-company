"""hwpx 의 줄·쪽 배치를 실제 편집기로 확정하고 쪽수와 PDF 를 얻는다.

엔진 고르기 (먼저 찾은 것)
  1) 이음오피스 CLI  `ieumoffice convert <hwpx> --to pdf`  — Windows·Mac·Linux 데스크톱 (무료, Apache-2.0)
  2) 한컴 한글 자동 조작(COM)                               — Windows + 한글 + pywin32
쪽수는 만들어진 PDF 의 쪽을 센다.

B 변환기(html2hwpx)는 배치 정보(linesegarray)를 쓰지 않는다 → 쪽수·쪽 나뉨은 한글이 계산한다.
그래서 굽고 나면 이 스크립트로 한 번 앉혀서 '쪽수 한도'(예: 본문 50쪽)를 확인한다.
사용자가 열어 둔 한글 창은 건드리지 않는다(숨긴 새 한글을 따로 띄운다).

    python -X utf8 tools/proposal/hwp_finish.py 제출본.hwpx [--limit 50] [--no-resave]
"""
import argparse
import json
import os
import sys


def _save_as(hwp, path, fmt):
    pset = hwp.HParameterSet.HFileOpenSave
    hwp.HAction.GetDefault("FileSaveAs_S", pset.HSet)
    pset.filename = path
    pset.Format = fmt
    return bool(hwp.HAction.Execute("FileSaveAs_S", pset.HSet))


def _pdf_pages(pdf):
    try:
        import fitz
        return fitz.open(pdf).page_count
    except Exception:
        import re
        return len(re.findall(rb"/Type\s*/Page[^s]", open(pdf, "rb").read())) or None


def finish_ieum(hwpx):
    import shutil
    import subprocess
    exe = shutil.which("ieumoffice")
    if not exe:                                   # 설치 직후라 PATH 에 아직 없을 때: 기본 설치 위치
        for c in (os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "IeumOffice", "resources", "cli", "ieumoffice.cmd"),
                  os.path.join("C:" + os.sep, "Program Files", "IeumOffice", "resources", "cli", "ieumoffice.cmd"),
                  "/Applications/IeumOffice.app/Contents/Resources/cli/ieumoffice"):
            if os.path.exists(c):
                exe = c
                break
    if not exe:
        return None
    src = os.path.abspath(hwpx)
    pdf = os.path.splitext(src)[0] + ".pdf"
    r = subprocess.run([exe, "convert", src, "--to", "pdf", "--out", pdf, "--force", "--json"],
                       capture_output=True, text=True, encoding="utf-8", timeout=600)
    if r.returncode != 0 or not os.path.exists(pdf):
        raise RuntimeError(f"이음오피스 변환 실패(코드 {r.returncode}): {(r.stderr or r.stdout)[:300]}")
    return {"file": src, "pdf": pdf, "pages": _pdf_pages(pdf), "engine": "ieumoffice"}


def finish(hwpx, pdf=True, resave=True):
    rep = finish_ieum(hwpx)
    if rep:
        return rep
    return finish_hwp(hwpx, pdf, resave)


def finish_hwp(hwpx, pdf=True, resave=True):
    import pythoncom
    import win32com.client as win32
    src = os.path.abspath(hwpx)
    rep = {"file": src, "pdf": None, "pages": None, "engine": "hwp"}
    pythoncom.CoInitialize()
    hwp = None
    try:
        hwp = win32.DispatchEx("HWPFrame.HwpObject")           # 새 한글(사용자 창과 따로)
        try:
            hwp.RegisterModule("FilePathCheckDLL", "FilePathCheckerModule")
        except Exception:
            pass
        try:
            hwp.XHwpWindows.Item(0).Visible = False
        except Exception:
            pass
        if not hwp.Open(src, "HWPX", "forceopen:true"):
            raise RuntimeError(f"한글이 파일을 열지 못했습니다: {src}")
        rep["pages"] = int(hwp.PageCount)
        if resave:
            _save_as(hwp, src, "HWPX")                        # 배치가 채워진 완성본
        if pdf:
            p = os.path.splitext(src)[0] + ".pdf"
            _save_as(hwp, p, "PDF")
            rep["pdf"] = p if os.path.exists(p) else None
    finally:
        if hwp is not None:
            try:
                hwp.Clear(1)
                hwp.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()
    return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("hwpx")
    ap.add_argument("--limit", type=int, default=0, help="쪽수 한도(넘으면 종료 코드 4)")
    ap.add_argument("--no-resave", action="store_true")
    a = ap.parse_args()
    r = finish(a.hwpx, resave=not a.no_resave)
    if a.limit:
        r["limit"] = a.limit
        r["over"] = (r["pages"] or 0) > a.limit
    print(json.dumps(r, ensure_ascii=False))
    sys.exit(4 if r.get("over") else 0)
