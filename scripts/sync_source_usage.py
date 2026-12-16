#!/usr/bin/env python3
"""Rebuild a readable usage ledger; never modify the source workbook."""
import argparse
import csv
import datetime as dt
import io
import json
from pathlib import Path
import sys

import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import PatternFill
import pipeline as p


def sync(root, marked_workbook=None):
    book = root / 'data/source_articles.xlsx'
    fingerprint = p.digest(book.read_bytes().hex())
    legacy = p.read_json(root / 'data/legacy_usage.json')
    history = {}
    for file in sorted((root / 'output').rglob('plan.json')):
        if 'preview' in file.relative_to(root / 'output').parts:
            continue
        folder = file.parent
        generated_ids = set()
        if (folder / 'articles.json').exists():
            value=p.read_json(folder/'articles.json')
            generated_ids={a['article_id'] for a in (value.get('articles',[]) if isinstance(value,dict) else value)}
        final = {f.stem:p.read_json(f) for f in (folder / 'final-receipts').glob('*.json')}
        receipts = {f.stem:p.read_json(f) for f in (folder / 'receipts').glob('*.json')}
        for article in p.read_json(file)['articles']:
            aid = article['article_id']
            receipt = final.get(aid, receipts.get(aid, {}))
            history.setdefault(article['source_key'], []).append({
                'article_id':aid, 'account_id':article['account_id'],
                'batch_path':str(folder.relative_to(root)),
                'article_status':'generated' if aid in generated_ids else 'reserved',
                'publication_status':receipt.get('status','not_submitted'),
            })
    wb = openpyxl.load_workbook(book)
    records = []
    canonical = p.load_sources(book, include_used=True)
    by_row = {(x['sheet'], x['row']): x for rows in canonical.values() for x in rows}
    _, previously_used_titles = p.collect_source_usage(root, legacy)
    for sheet in ('腾讯云', 'Sheet2'):
        ws = wb[sheet]
        for number, values in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
            title, body = str(values[1] or '').strip(), str(values[8] or '').strip()
            if not title or not body:
                continue
            source = by_row[(sheet, number)]
            key = source['source_key']
            original = str(values[0]).strip() == '1'
            imported = key in legacy.get('source_keys', [])
            refs = history.get(key, [])
            used = original or imported or bool(refs)
            reasons = (["original_used_mark"] if original else []) + (["legacy_delivered"] if imported else []) + (["planned_or_generated"] if refs else [])
            row = {'sheet':sheet, 'row':number, 'title':title, 'source_key':key,
                   **({'source_body_sha256':p.digest(body)} if source.get('source_mode') != p.TITLE_ABSTRACT_MODE else {}),
                   'used':used, 'actually_consumed':used, 'usage_reasons':reasons,
                   'articles':refs, 'eligible_for_new_topic':not used}
            if source.get('source_mode') == p.TITLE_ABSTRACT_MODE:
                row.update(p.abstract_identity(source))
                row['source_document'] = source['source_document']
                row['source_line'] = source['source_line']
            records.append(row)
            if used and marked_workbook:
                cell = ws.cell(number,1)
                cell.value = 1
                cell.fill = PatternFill('solid',fgColor='D9EAD3')
                cell.comment = Comment('已使用，不重复选题。' + '; '.join(reasons) + '\n' + '\n'.join(sorted({x['batch_path'] for x in refs})), 'QuantDash workflow')
    supplement = root / 'data/title_abstract_sources.json'
    if supplement.exists():
        data = p.read_json(supplement)
        # Validate all intake before recording status; do not reserve a topic here.
        p.load_abstract_sources(supplement, data['not_before'])
        for source in data['records']:
            ident = p.abstract_identity(source)
            key = 'Sheet2:title-abstract:' + ident['source_title_abstract_sha256']
            refs = history.get(key, [])
            imported = key in legacy.get('source_keys', [])
            used = imported or bool(refs)
            records.append({'sheet':'Sheet2','row':None,'title':source['title'],'source_key':key,
                **ident,'source_document':source['source_document'],'source_line':source['source_line'],
                'source_idea_id':source['id'],'used':used,'actually_consumed':used,
                'usage_reasons':(['legacy_delivered'] if imported else [])+(['planned_or_generated'] if refs else []),
                'articles':refs,'eligible_for_new_topic':not used and source['review_status']=='eligible',
                'not_before':data['not_before'],'review_status':source['review_status']})
    consumed_titles = previously_used_titles | {p.title_key(row['title']) for row in records if row['used']}
    for row in records:
        if not row['used'] and p.title_key(row['title']) in consumed_titles:
            row.update(used=True,eligible_for_new_topic=False)
            row['usage_reasons'].append('same_title_already_used')
            if marked_workbook and row['row'] is not None:
                cell=wb[row['sheet']].cell(row['row'],1)
                cell.value=1
                cell.fill=PatternFill('solid',fgColor='FFF2CC')
                cell.comment=Comment('同名标题已使用，此记录未重新生成，但禁止再选。','QuantDash workflow')
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date().isoformat()
    for row in records:
        if row.get('not_before', today) > today:
            row['eligible_for_new_topic'] = False
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    p.write_json(root / 'data/source_usage.json', {'updated_at':now,
        'note':'used表示已消耗或同名禁选，不等于发布成功。actually_consumed区分实际消费与同名重复记录。失败、驳回、未知和未发布已生成稿全部排除复用。',
        'source_workbook_unchanged':True, 'records':records})
    header = ['工作表','Excel行号','原标题','是否已使用','可用于新选题','使用原因','批次','文章ID','账号','发布状态','来源标识']
    output = io.StringIO(newline='')
    writer = csv.writer(output,lineterminator='\n');writer.writerow(header)
    md = ['# 已用标题与素材台账','',f'更新时间（UTC）：{now}。原表不回写。已用包括历史交付、已占用、已生成、失败和未知，不等于发布成功。同名重复记录另标禁选，不冒充已生成。', '',
          '全量可检索数据见 `source_usage.csv` / `source_usage.json`；下面列出已用记录。', '',
          '| 工作表 | 行号 | 标题 | 标记 | 批次 |','| --- | --- | --- | --- | --- |']
    for row in records:
        refs = row['articles'];batches = sorted({x['batch_path'] for x in refs})
        values = [row['sheet'],row['row'] if row['row'] is not None else '补充:'+row.get('source_idea_id',''),row['title'],'已使用' if row['actually_consumed'] else '同名禁选' if row['used'] else '未使用',
                  '是' if row['eligible_for_new_topic'] else '否',';'.join(row['usage_reasons']),';'.join(batches),
                  ';'.join(x['article_id'] for x in refs),';'.join(x['account_id'] for x in refs),
                  ';'.join(x['publication_status'] for x in refs),row['source_key']]
        writer.writerow(values)
        if row['used']:
            label='已用，勿复用' if row['actually_consumed'] else '同名题已用，本记录禁选'
            md.append(f"| {row['sheet']} | {(row['row'] if row['row'] is not None else '补充:'+row.get('source_idea_id',''))} | {row['title'].replace('|','/')} | {label} | {'; '.join(batches) or '; '.join(row['usage_reasons'])} |")
    (root / 'data/source_usage.csv').write_text('\ufeff'+output.getvalue())
    (root / 'data/SOURCE-USAGE.md').write_text('\n'.join(md)+'\n')
    if marked_workbook:
        detail = wb.create_sheet('使用台账') if '使用台账' not in wb.sheetnames else wb['使用台账']
        detail.append(header)
        for row in list(csv.reader(io.StringIO(output.getvalue())))[1:]:detail.append(row)
        detail.freeze_panes='A2'
        Path(marked_workbook).parent.mkdir(parents=True,exist_ok=True)
        wb.save(marked_workbook)
    wb.close()
    assert p.digest(book.read_bytes().hex()) == fingerprint
    return {'rows':len(records),'blocked':sum(x['used'] for x in records),
            'actually_consumed':sum(x['actually_consumed'] for x in records),
            'same_title_blocked':sum(x['used'] and not x['actually_consumed'] for x in records),
            'remaining':sum(x['eligible_for_new_topic'] for x in records),'original_workbook_unchanged':True}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=p.ROOT)
    parser.add_argument('--marked-workbook',type=Path)
    args=parser.parse_args()
    print(json.dumps(sync(args.root,args.marked_workbook),ensure_ascii=False))
