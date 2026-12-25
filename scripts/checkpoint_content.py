#!/usr/bin/env python3
"""Save reviewed manuscripts incrementally; check public links without submitting articles."""
import argparse
import ast
import collections
import datetime as dt
import itertools
import json
from pathlib import Path
import re
import subprocess

import pipeline as p
import lab_health
import skill_links


def checkpoint(root,date,batch=None):
    day=p.batch_directory(root,date,batch)
    plan=p.read_json(day/'plan.json');inputs=p.read_json(day/'inputs.json')
    editorial=p.read_json(day/'editorial-input.json')
    health = None
    changed = {}
    if date >= '2026-12-20':
        if any((day / folder).exists() for folder in ('receipts', 'final-receipts', 'publication-evidence')):
            raise ValueError('Publication already started. Do not modify this batch.')
        if (day/'validated.json').exists():
            saved = p.read_json(day/'validated.json')['articles']
            current = p.validate_articles(plan, p.read_json(day/'articles.json'))
            if current != saved:
                raise ValueError('Archived content changed; explicit revision required')
            p.verify_content_review(root, day, date, current)
            for item in saved:
                key = item['article_id'].split('_', 1)[1]
                text = (day/'manuscripts'/(key+'.md')).read_text().strip()
                if text != '# ' + item['title'] + '\n\n' + item['body_markdown'].strip():
                    raise ValueError(f'{key}: archived manuscript requires explicit revision')
            return {'status':'complete', 'articles':len(saved), 'expected':plan['expected_articles'],
                    'archived':True}
        # Match the existing server prepare-draft contract before signing new
        # content or checking links. Archived batches above stay immutable.
        for expected in plan['articles']:
            key = expected['article_id'].split('_', 1)[1]
            if not (day/'manuscripts'/(key+'.md')).exists():
                continue
            summary = editorial[key].get('summary')
            if not isinstance(summary, str) or len(summary.strip()) < 30:
                raise ValueError(f'{key}: summary must contain at least 30 characters; '
                                 'revise unsigned content before archival')
        health = lab_health.recent_report(root, dt.datetime.now(dt.timezone.utc))
        complete_set = all((day/'manuscripts'/(a['article_id'].split('_',1)[1]+'.md')).exists()
                           for a in plan['articles'])
        skills = skill_links.snapshot(root, date) if complete_set else None
    articles=[];reviews=[];python_blocks=shell_blocks=json_blocks=text_blocks=0
    for expected in plan['articles']:
        aid=expected['article_id'];key=aid.split('_',1)[1]
        file=day/'manuscripts'/(key+'.md')
        if not file.exists():continue
        meta=editorial[key]
        title,body=file.read_text().strip().split('\n\n',1)
        if not title.startswith('# '):raise ValueError(f'{key}: title missing')
        if health is not None:
            updated, check = lab_health.footer(title[2:], skill_links.strip(body), expected['platform'], health)
            selected = None
            if skills:
                updated, selected = skill_links.footer(title[2:], updated, expected['platform'], skills)
            if updated != body:
                changed[file] = title + '\n\n' + updated + '\n'
                body = updated
            meta.pop('lab_omission_reason', None)
            if check['status'] == 'offline':
                meta['lab_omission_reason'] = '独立检查两次返回站点错误，未找到已验证的备用入口'
            if check['status'] == 'unknown':
                print(f'{key}: MarketLab unverified, retained canonical URL')
        raw={'article_id':aid,'title':title[2:],'body_markdown':body,'summary':meta['summary']}
        single={**plan,'expected_articles':1,'articles':[expected]}
        article=p.validate_articles(single,{'articles':[raw]})[0]
        for language,code in re.findall(r'^```([^\n]*)\n(.*?)^```\s*$',body,re.M|re.S):
            if language=='python':ast.parse(code);python_blocks+=1
            elif language=='bash':
                result=subprocess.run(['bash','-n'],input=code,text=True,capture_output=True)
                if result.returncode:raise ValueError(f'{key}: shell syntax failed')
                shell_blocks+=1
            elif language=='json':json.loads(code);json_blocks+=1
            elif language=='text':text_blocks+=1
            else:raise ValueError(f'{key}: unspecified code language')
        source=inputs[expected['source_key']]
        if meta.get('editorial_status')!='passed' or not meta.get('coverage') or not meta.get('technical_notes'):
            raise ValueError(f'{key}: editorial review missing')
        articles.append(raw)
        review={'article_id':aid,'content_sha256':article['content_sha256'],
                'source_sheet':expected['source_sheet'],'source_row':expected['source_row'],
                'article_chars':len(body),'article_faq_count':len(re.findall(r'^\*\*Q：',body,re.M)),
                'editorial_status':'passed','coverage':meta['coverage'],'technical_notes':meta['technical_notes']}
        if health is not None:
            review['lab_check'] = check
            review['skill_link'] = selected
        if isinstance(meta.get('lab_omission_reason'), str) and meta['lab_omission_reason'].strip():
            review['lab_omission_reason'] = meta['lab_omission_reason'].strip()
        if source.get('source_mode') == p.TITLE_ABSTRACT_MODE:
            review.update(p.abstract_review_evidence(source, meta))
            review['source_abstract_chars'] = len(source['abstract'])
        else:
            review.update(source_body_sha256=p.digest(source['body_markdown']),
                          source_chars=len(source['body_markdown']),
                          source_faq_count=len(p.source_faq_questions(source['body_markdown'])))
        reviews.append(review)
    complete=len(articles)==plan['expected_articles']
    if health is not None:
        for file, content in changed.items():
            file.write_text(content, encoding='utf-8')
        if editorial != p.read_json(day/'editorial-input.json'):
            p.write_json(day/'editorial-input.json', editorial)
    p.write_json(day/'articles.json',{'date':date,'status':'complete' if complete else 'in_progress','articles':articles})
    report={'standard':'full-source-r1','status':'passed' if complete else 'in_progress',
            'reviewed_at':dt.datetime.now(dt.timezone.utc).isoformat(),'articles':len(articles),
            'expected_articles':plan['expected_articles'],'source_records':len(inputs),
            'python_blocks_syntax_checked':python_blocks,'bash_blocks_syntax_checked':shell_blocks,
            'json_blocks_syntax_checked':json_blocks,'text_blocks_preserved':text_blocks,
            'live_article_code_executed':False,'reviews':reviews}
    if health is not None and skills:
        report['skill_check'] = skills
        print('SkillHub:', skills, 'linked:', sum(bool(r.get('skill_link')) for r in reviews))
    p.write_json(day/'quality-review.json',report)
    if complete:
        validated=p.validate_articles(plan,{'articles':articles})
        def prose(body):
            body=re.sub(r'```.*?```','',body,flags=re.S)
            return {x.strip() for x in body.split('\n\n') if len(x.strip())>45 and not x.lstrip().startswith(('|','#','-','['))}
        for a,b in itertools.combinations(validated,2):
            if a['group']==b['group'] and a['slot']==b['slot'] and a['platform']!='tencent-cloud' and b['platform']!='tencent-cloud':
                if prose(a['body_markdown'])&prose(b['body_markdown']):raise ValueError(f'{a["article_id"]}: reused prose paragraph')
        p.verify_content_review(root,day,date,validated)
        p.render(root,date,batch)
    rows=['# '+date+' 内容检查点','',f'完整稿 {len(articles)}/{plan["expected_articles"]} 篇；状态：'+('已完成内容复核' if complete else '生成中，不能发布')+'。',
          '',f'Python语法检查{python_blocks}块，Shell语法检查{shell_blocks}块。未执行文章中的联网命令或模型调用。',
          '', '| 文章ID | 来源字符 | 正文字符 | FAQ 来源/正文 |','| --- | --- | --- | --- |']
    for r in reviews:
        src = '摘要 ' + str(r['source_abstract_chars']) if r.get('source_mode') == p.TITLE_ABSTRACT_MODE else r['source_chars']
        rows.append(f"| {r['article_id']} | {src} | {r['article_chars']} | {r.get('source_faq_count', '无参考原文')}/{r['article_faq_count']} |")
    if health is not None and skills:
        gate = skills['tencent']
        rejected = list(gate.get('history', {}).values()).count('rejected')
        status = '开启' if gate['enabled'] else '暂停'
        rows += ['', '## SkillHub 体验链接', '',
                 f"腾讯云{status}，近期审核拒绝 {rejected} 篇。核验时间 {skills['checked_at']}。"]
        rows += [f"- {r['article_id']} · {r['skill_link']}" for r in reviews if r.get('skill_link')]
    rows+=['','## 技术复核记录']
    for r in reviews:rows.append(f"- {r['article_id']}：{r['technical_notes']}")
    (day/'QUALITY-REVIEW.md').write_text('\n'.join(rows)+'\n')
    completed_ids={a['article_id'] for a in articles}
    pending=[a['article_id'] for a in plan['articles'] if a['article_id'] not in completed_ids]
    (day/'STATUS.md').write_text('# '+date+' 自动生成状态\n\n'+f'完整稿{len(articles)}/{plan["expected_articles"]}篇。'+('整批内容验收通过。' if complete else '尚未完成，不得发布。')+'\n\n本任务只生成归档，没有创建平台草稿，没有提交文章。production_enabled=false。完整正文、来源及哈希见articles.json/quality-review.json；原Excel不回写。\n\n'+('待完成：\n\n'+'\n'.join('- '+x for x in pending) if pending else '合稿：articles.md；内容验收：QUALITY-REVIEW.md。')+'\n')
    return {'status':'complete' if complete else 'in_progress','articles':len(articles),'expected':plan['expected_articles'],'python_blocks':python_blocks,'shell_blocks':shell_blocks}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--date',required=True);parser.add_argument('--root',type=Path,default=p.ROOT)
    parser.add_argument('--batch')
    args=parser.parse_args();print(checkpoint(args.root,args.date,args.batch))
