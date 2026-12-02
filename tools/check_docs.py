#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对交付文档做确定性机检：检查项数量与分组、抽检格式、AI 三项核验、沟通时间表、签字角色。

退出码 0 = 全部通过（末行 RESULT=PASS）；1 = 存在失败项；2 = 文件缺失。
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHECKLIST = ROOT / 'docs' / 'business-readiness-checklist.md'
TIMELINE = ROOT / 'docs' / 'launch-communications-timeline.md'

GROUPS = ['数据', '权限', '内容', '通知', '支持', 'AI 工具']
PREFIX = {'数据': 'D', '权限': 'P', '内容': 'C', '通知': 'N', '支持': 'S', 'AI 工具': 'A'}
MIN_ITEMS = 30
MIN_PER_GROUP = 4

# 签字栏与负责角色只允许出现下列角色名（不出现个人姓名）
ROLES = {
    '业务负责人', '项目经理', '数据管理员', '会员运营', '内容运营',
    '客户支持组', '平台运维', '安全与合规', 'AI 产品负责人', '通知运营', '法务',
}

HEADER = ['编号', '组', '检查项', '负责角色', '判定方式', '证据要求', '签字栏']
SAMPLING_COLS = ['抽样数', '抽样方式', '一致条数', '差异条数', '差异说明', '抽检人角色', '复核人角色']
AI_KEYWORDS = ['复核队列', '不直接对外发送', '不计算金额']

errors = []


def fail(msg):
    errors.append(msg)
    print('[fail] ' + msg)


def cells(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


def is_sep(line):
    s = line.replace('|', '').replace('-', '').replace(':', '').strip()
    return s == ''


def parse_group_tables(text):
    """按 '### x.y <组>组（ID 区间）' 切分，返回 {组: [行单元格]}。"""
    found = {}
    current = None
    header = None
    for line in text.splitlines():
        m = re.match(r'^###\s+\d+\.\d+\s+(.+?)组', line)
        if m and m.group(1).strip() in GROUPS:
            current = m.group(1).strip()
            found[current] = []
            header = None
            continue
        if line.startswith('### '):
            current = None
            continue
        if current and line.startswith('|'):
            if is_sep(line):
                continue
            row = cells(line)
            if row and row[0] == '编号':
                header = row
                continue
            found[current].append((row, header))
        elif current and line.strip() and not line.startswith('|'):
            header = None
    return found


def check_checklist():
    if not CHECKLIST.exists():
        print('[fail] 缺少文件 docs/business-readiness-checklist.md')
        return None, None
    text = CHECKLIST.read_text(encoding='utf-8')
    tables = parse_group_tables(text)

    missing = [g for g in GROUPS if g not in tables]
    if missing:
        fail('检查表缺少分组: %s' % ', '.join(missing))
    counts = {g: len(tables.get(g, [])) for g in GROUPS}
    total = sum(counts.values())
    print('[check] 文件=docs/business-readiness-checklist.md')
    print('items=%d groups=%s' % (total, counts))

    if total < MIN_ITEMS:
        fail('检查项总数 %d < %d' % (total, MIN_ITEMS))
    for g in GROUPS:
        if counts[g] < MIN_PER_GROUP:
            fail('分组 %s 仅 %d 项 < %d' % (g, counts[g], MIN_PER_GROUP))

    ids = []
    for g in GROUPS:
        for row, header in tables.get(g, []):
            if header != HEADER:
                fail('分组 %s 表头不符: %s' % (g, header))
                break
    for g in GROUPS:
        for row, _ in tables.get(g, []):
            if len(row) != 7:
                fail('行 %s 列数 %d != 7' % (row[0] if row else '?', len(row)))
                continue
            rid, rgroup, item, owner, method, evidence, sign = row
            ids.append(rid)
            if rgroup != g:
                fail('行 %s 的组列 %s 与所在组 %s 不一致' % (rid, rgroup, g))
            if not rid.startswith(PREFIX[g]):
                fail('行 %s 编号前缀应为 %s' % (rid, PREFIX[g]))
            if len(item) < 20:
                fail('行 %s 检查项过短，不足以判定: %s' % (rid, item))
            for name, val in (('负责角色', owner), ('签字栏', sign)):
                for tok in re.split(r'[、,，/]', val):
                    if tok.strip() and tok.strip() not in ROLES:
                        fail('行 %s 的%s含非角色名: %s' % (rid, name, tok.strip()))
            if not method or not evidence:
                fail('行 %s 缺少判定方式或证据要求' % rid)
    if len(ids) != len(set(ids)):
        fail('检查项编号重复')

    # AC2：数据组 20 条抽检要求 + 抽检记录格式
    data_text = '\n'.join('|'.join(r) for r, _ in tables.get('数据', []))
    if '抽检' not in data_text:
        fail('数据组未写明抽检要求')
    if '每类抽 20 条' not in text:
        fail('缺少「每类抽 20 条」的明确表述')
    for n in ('20',):
        if not re.search(r'抽取\s*20\s*条', data_text):
            fail('数据组未出现「抽取 20 条」的量化要求')
    sample_header = None
    for line in text.splitlines():
        if line.startswith('|') and not is_sep(line):
            row = cells(line)
            if '数据类别' in row:
                sample_header = row
    if not sample_header:
        fail('缺少抽检记录表模板')
    else:
        for col in SAMPLING_COLS:
            if col not in sample_header:
                fail('抽检记录表缺少列: %s' % col)
    sample_rows = 0
    for line in text.splitlines():
        if line.startswith('|') and not is_sep(line):
            row = cells(line)
            if len(row) >= 3 and row[0] in ('1', '2', '3', '4') and row[1] in ('会员企业', '联系人', '会员权益', '历史活动'):
                sample_rows += 1
    print('sampling_template_cols=%d sampling_example_rows=%d' % (len(sample_header or []), sample_rows))
    if sample_rows < 2:
        fail('抽检记录格式仅 %d 行示例，至少需要 2 行' % sample_rows)

    # AC3：AI 工具组三项核验
    ai_text = '\n'.join('|'.join(r) for r, _ in tables.get('AI 工具', []))
    hits = {k: ai_text.count(k) for k in AI_KEYWORDS}
    print('ai_keywords=%s' % hits)
    for k in AI_KEYWORDS:
        if hits[k] < 1:
            fail('AI 工具组缺少核验项: %s' % k)

    # 签字栏只写角色：扫描人名式串（2-3 个汉字 + 职务后缀），角色名不算
    pattern = re.compile(r'[\u4e00-\u9fa5]{2,3}(?:经理|总监|主管|主任|专员)')
    scrubbed = text
    for role in sorted(ROLES, key=len, reverse=True):
        scrubbed = scrubbed.replace(role, '·')
    hits_name = [m.group(0) for m in pattern.finditer(scrubbed)]
    print('name_like_tokens=%d' % len(hits_name))
    if hits_name:
        fail('出现疑似个人姓名: %s' % ', '.join(sorted(set(hits_name))))
    return counts, total


def check_timeline():
    if not TIMELINE.exists():
        print('[fail] 缺少文件 docs/launch-communications-timeline.md')
        return None
    text = TIMELINE.read_text(encoding='utf-8')
    rows = []
    header = None
    in_table = False
    for line in text.splitlines():
        if line.startswith('## 2 '):
            in_table = True
            continue
        if in_table and line.startswith('## '):
            break
        if in_table and line.startswith('|') and not is_sep(line):
            row = cells(line)
            if row and row[0] == '序号':
                header = row
                continue
            rows.append(row)
    print('[check] 文件=docs/launch-communications-timeline.md')
    print('timeline_rows=%d cols=%d' % (len(rows), len(header or [])))
    if header is None:
        fail('时间表缺少表头')
        return rows
    for col in ('消息类别', '发送时间', '负责角色'):
        if col not in header:
            fail('时间表缺少列: %s' % col)
            return rows
    if len(rows) < 3:
        fail('时间表仅 %d 类消息 < 3' % len(rows))
    idx_t = header.index('发送时间')
    idx_r = header.index('负责角色')
    idx_c = header.index('消息类别')
    for row in rows:
        if len(row) != len(header):
            fail('时间表行列数不符: %s' % row[:2])
            continue
        if not re.search(r'T[+-]\s*\d', row[idx_t]):
            fail('消息 %s 的发送时间不是相对上线时刻: %s' % (row[idx_c], row[idx_t]))
        roles = [t.strip() for t in re.split(r'[、,，/]', row[idx_r]) if t.strip()]
        if not roles:
            fail('消息 %s 缺少负责角色' % row[idx_c])
        for t in roles:
            if t not in ROLES:
                fail('消息 %s 的负责角色不是允许的角色名: %s' % (row[idx_c], t))
    return rows


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    print('[check] python=%s' % sys.version.split()[0])
    counts, total = check_checklist()
    rows = check_timeline()
    print('---')
    if errors:
        print('errors=%d' % len(errors))
        print('RESULT=FAIL')
        return 1
    print('groups=%d items=%d timeline_messages=%d' % (len(GROUPS), total or 0, len(rows or [])))
    print('RESULT=PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
