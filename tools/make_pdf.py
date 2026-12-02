#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 docs 下的 Markdown 文档渲染为 PDF（中文用系统微软雅黑，TTC 取第 0 个子字体）。

用法：python tools/make_pdf.py
输出：与源文件同目录的 .pdf，并打印每份文件的页数与字节数；末行 RESULT=PASS。
"""

import os
import pathlib
import sys

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer,
                                Table, TableStyle)

ROOT = pathlib.Path(__file__).resolve().parents[1]
# 字体解析顺序：环境变量 CJK_FONT_PATH > 常见中文字体（Windows / macOS / Linux 发行版路径）。
# 仓库里已提交三份 PDF 成品，读交付物不需要重新生成；只有在需要重出 PDF 时才依赖本机存在一款中文字体。
CJK_FONT_CANDIDATES = [
    pathlib.Path('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'),
    pathlib.Path('/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc'),
    pathlib.Path('/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf'),
    pathlib.Path('/System/Library/Fonts/PingFang.ttc'),
    pathlib.Path('C:/Windows/Fonts/msyh.ttc'),
    pathlib.Path('C:/Windows/Fonts/simsun.ttc'),
]

SOURCES = [
    ('docs/business-readiness-checklist.md', 'docs/business-readiness-checklist.pdf'),
    ('docs/launch-communications-timeline.md', 'docs/launch-communications-timeline.pdf'),
    ('examples/filled-sample.md', 'examples/filled-sample.pdf'),
]

PAGE = landscape(A4)
MARGIN = 14 * mm
AVAIL = PAGE[0] - 2 * MARGIN


def resolve_cjk_font():
    override = os.environ.get('CJK_FONT_PATH')
    if override:
        return pathlib.Path(override)
    for candidate in CJK_FONT_CANDIDATES:
        if candidate.exists():
            return candidate
    listed = '\n  '.join(str(p) for p in CJK_FONT_CANDIDATES)
    raise SystemExit('缺少中文字体。请安装任意一款中文 TrueType/OpenType 字体，或用 CJK_FONT_PATH 指向字体文件。已尝试：\n  ' + listed)


def register_fonts():
    reg = resolve_cjk_font()
    bold = pathlib.Path(os.environ.get('CJK_FONT_BOLD_PATH') or (str(reg.parent / 'msyhbd.ttc') if reg.name.lower().startswith('msyh') else str(reg)))
    pdfmetrics.registerFont(TTFont('CJK', str(reg), subfontIndex=0))
    if bold.exists():
        pdfmetrics.registerFont(TTFont('CJKBold', str(bold), subfontIndex=0))
    else:
        pdfmetrics.registerFont(TTFont('CJKBold', str(reg), subfontIndex=0))
    pdfmetrics.registerFontFamily('CJK', normal='CJK', bold='CJKBold')


STYLES = {
    'title': ParagraphStyle('title', fontName='CJKBold', fontSize=17, leading=23,
                            spaceAfter=8, textColor=colors.HexColor('#1a1a1a')),
    'h1': ParagraphStyle('h1', fontName='CJKBold', fontSize=13, leading=18,
                         spaceBefore=10, spaceAfter=6, keepWithNext=1,
                         textColor=colors.HexColor('#222222')),
    'h2': ParagraphStyle('h2', fontName='CJKBold', fontSize=11, leading=15,
                         spaceBefore=8, spaceAfter=4, keepWithNext=1),
    'body': ParagraphStyle('body', fontName='CJK', fontSize=8.8, leading=13.5, spaceAfter=4),
    'quote': ParagraphStyle('quote', fontName='CJK', fontSize=7.6, leading=11.5,
                            textColor=colors.HexColor('#555555'), leftIndent=6,
                            spaceAfter=8, backColor=colors.HexColor('#f4f4f4'),
                            borderPadding=3),
    'li': ParagraphStyle('li', fontName='CJK', fontSize=8.8, leading=13.5,
                         leftIndent=12, bulletIndent=3, spaceAfter=2),
}


def esc(s):
    return (s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


def split_row(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


def is_sep(line):
    s = line.replace('|', '').replace('-', '').replace(':', '').strip()
    return s == '' and '|' in line


def build_table(rows):
    ncols = max(len(r) for r in rows)
    rows = [r + [''] * (ncols - len(r)) for r in rows]
    fs = 7.2 if ncols <= 7 else (6.4 if ncols <= 9 else 5.4)
    cell = ParagraphStyle('cell', fontName='CJK', fontSize=fs, leading=fs + 2.2)
    head = ParagraphStyle('head', fontName='CJKBold', fontSize=fs, leading=fs + 2.2)
    data = []
    for i, r in enumerate(rows):
        st = head if i == 0 else cell
        data.append([Paragraph(esc(c), st) for c in r])
    # 列宽：短列（编号、组、角色等）按最长单元格固定，不做换行；长列按内容宽度分配剩余空间
    fixed = [0.0] * ncols
    desired = [0.0] * ncols
    for c in range(ncols):
        longest = max(pdfmetrics.stringWidth(r[c], 'CJK', fs) for r in rows)
        desired[c] = longest + 5
        longest_cell = max(len(r[c]) for r in rows)
        if longest_cell <= 10:
            fixed[c] = desired[c]
    rest = AVAIL - sum(fixed)
    flex = [c for c in range(ncols) if fixed[c] == 0.0]
    widths = list(fixed)
    if flex:
        weight_sum = sum(desired[c] for c in flex)
        for c in flex:
            widths[c] = max(rest, 40.0) * desired[c] / weight_sum
    else:
        scale = AVAIL / sum(widths)
        widths = [w * scale for w in widths]
    t = Table(data, colWidths=widths, repeatRows=1, hAlign='LEFT')
    t.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#999999')),
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#e8edf3')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 2.5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 2.5),
        ('TOPPADDING', (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
    ]))
    return t


def parse(path):
    lines = path.read_text(encoding='utf-8').splitlines()
    flow = []
    i = 0
    tables = 0
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith('|') and i + 1 < len(lines) and is_sep(lines[i + 1]):
            block = [s]
            i += 2
            while i < len(lines) and lines[i].strip().startswith('|'):
                block.append(lines[i].strip())
                i += 1
            flow.append(build_table([split_row(b) for b in block]))
            flow.append(Spacer(1, 5))
            tables += 1
            continue
        if s.startswith('# '):
            flow.append(Paragraph(esc(s[2:]), STYLES['title']))
        elif s.startswith('## '):
            flow.append(Paragraph(esc(s[3:]), STYLES['h1']))
        elif s.startswith('### '):
            flow.append(Paragraph(esc(s[4:]), STYLES['h2']))
        elif s.startswith('> '):
            flow.append(Paragraph(esc(s[2:]), STYLES['quote']))
        elif s.startswith('- '):
            flow.append(Paragraph(esc(s[2:]), STYLES['li'], bulletText='•'))
        elif s[:3].rstrip('.').isdigit() and s[1:3].rstrip('.') == '.':
            flow.append(Paragraph(esc(s), STYLES['li']))
        else:
            flow.append(Paragraph(esc(s), STYLES['body']))
        i += 1
    return flow, tables


def decode_hint(raw):
    return raw.decode('utf-8', errors='replace')


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    register_fonts()
    print('[pdf] page=landscape-A4 margin=%dpt font=msyh.ttc' % int(MARGIN))
    pages_total = 0
    for src, dst in SOURCES:
        sp = ROOT / src
        dp = ROOT / dst
        if not sp.exists():
            print('[fail] 缺少源文件 %s' % src)
            print('RESULT=FAIL')
            return 1
        flow, tables = parse(sp)
        doc = SimpleDocTemplate(str(dp), pagesize=PAGE, leftMargin=MARGIN,
                                rightMargin=MARGIN, topMargin=MARGIN,
                                bottomMargin=MARGIN, title=sp.stem,
                                author='clawhunt-2919')

        def footer(canv, d):
            canv.saveState()
            canv.setFont('CJK', 6.5)
            canv.setFillColor(colors.HexColor('#777777'))
            canv.drawString(MARGIN, 8 * mm, sp.name)
            canv.drawRightString(PAGE[0] - MARGIN, 8 * mm, 'p.%d' % canv.getPageNumber())
            canv.restoreState()

        doc.build(flow, onFirstPage=footer, onLaterPages=footer)
        raw = dp.read_bytes()
        pages = len(PdfReader(str(dp)).pages)
        size = len(raw)
        pages_total += pages
        print('[pdf] source=%s -> %s pages=%d bytes=%d tables=%d' % (src, dst, pages, size, tables))
        if pages < 1 or size < 1000:
            print('[fail] %s 页数或字节数异常' % dst)
            print('RESULT=FAIL')
            return 1
    print('[pdf] files=%d pages_total=%d' % (len(SOURCES), pages_total))
    print('RESULT=PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
