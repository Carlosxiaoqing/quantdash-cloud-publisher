#!/usr/bin/env python3
"""Deterministic planning, validation, rendering and SSH delivery. No model API."""
import argparse
import ast
import base64
import contextlib
import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NAMES = {'csdn': 'CSDN', 'tencent-cloud': '腾讯云开发者社区', 'zhihu': '知乎', 'juejin': '稀土掘金'}


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def title_key(value):
    return re.sub(r'[\W_]+', '', value.casefold().replace('alphafeed', 'quantdash'))


def source_faq_questions(body):
    """Count source questions even when the FAQ uses unlabelled question lines."""
    explicit = re.findall(r'^Q[：:]\s*(.+)$', body, re.M)
    if explicit:
        return explicit
    active, questions = False, []
    for line in body.splitlines():
        text = re.sub(r'^#{1,6}\s*', '', line.strip()).strip('*').strip()
        if re.match(r'^(?:常见问题|FAQ)(?:\s|[（(:：]|$)', text, re.I):
            active = True
            continue
        if active and re.match(r'^(?:小结|总结|示例来源|参考|结语)(?:\s|[：:]|$)', text):
            break
        if active and text.endswith(('？', '?')):
            questions.append(text)
    return questions


TITLE_ABSTRACT_MODE = 'title-abstract'
SDK_QUICKSTART = 'https://docs.quantdash.net/zh-Hans/sdk/python-quickstart'
DEFAULT_TECHNICAL_REFERENCES = [
    SDK_QUICKSTART,
    'https://github.com/quantdash-net/quantdash-akshare-adapter/blob/2c4af2af89ef434e001e1fe6a370c63fa5b8b7f3/docs/compatibility.md',
    'https://github.com/akfamily/akshare',
]
IDEA_HEADERS = {'文章思路', '写作思路', '参考思路'}
TITLE_HEADERS = {'原文标题', '文章标题', '标题'}
TITLE_ABSTRACT_STANDARD = 'title-abstract-r1'
TITLE_ABSTRACT_COVERAGE = {'problem', 'method', 'example', 'limitations', 'references'}
TITLE_ABSTRACT_NEEDS = ('title', 'abstract', 'id', 'source_document', 'source_line',
                        'supported', 'forbidden', 'references', 'reference_article_status')
MISSING_FULL_TEXT_FIELDS = {'body_markdown', 'body_sha256', 'source_body_sha256', 'source_sha256'}


def abstract_identity(source):
    """Bind exact intake text and its technical boundaries, never a fake body hash."""
    label = source.get('id', 'unknown')
    if ('source_mode' in source and source['source_mode'] != TITLE_ABSTRACT_MODE
            or source.get('reference_article_status') != 'missing'
            or MISSING_FULL_TEXT_FIELDS.intersection(source)):
        raise ValueError(f'{label}: supplemental source must have no reference article or full-body digest')
    if not all(isinstance(source.get(k), str) and source[k].strip() == source[k] and source[k]
               for k in ('id', 'title', 'abstract', 'supported', 'forbidden', 'source_document')):
        raise ValueError(f'{label}: supplemental source fields invalid')
    workbook_idea = source.get('input_type') == 'workbook-writing-idea'
    if workbook_idea:
        sheet = source.get('sheet')
        row = source.get('row')
        if (sheet not in ('Sheet2', '腾讯云') or type(row) is not int or row < 2
                or source['source_document'] != 'data/source_articles.xlsx'
                or source['source_line'] != row
                or source['id'] != f'xlsx-{sheet}-{row}'
                or source.get('writing_idea') != source['abstract']):
            raise ValueError(f'{label}: workbook writing-idea provenance invalid')
    elif (not re.fullmatch(r'A[0-9]{2,}', source['id']) or int(source['id'][1:]) == 0
            or source['source_document'] != 'idea.md'
            or type(source.get('source_line')) is not int or source['source_line'] < 1):
        raise ValueError(f'{label}: supplemental source provenance invalid')
    if not title_key(source['title']) or len(source['abstract']) < 20:
        raise ValueError(f'{label}: title and a substantive writing idea are required')
    if not workbook_idea:
        for field in ('title', 'abstract'):
            if '\n' in source[field] or '\r' in source[field]:
                raise ValueError(f'{label}: supplemental source must keep one-line idea.md fields')
    refs = source.get('references')
    if (not isinstance(refs, list) or not refs or len(refs) > 4
            or len(refs) != len(set(str(url) for url in refs))
            or any(not isinstance(url, str) or not re.fullmatch(
                r'https://(?:docs\.quantdash\.net/zh-Hans/sdk/[^\s]+|'
                r'github\.com/(?:quantdash-net/quantdash-akshare-adapter|akfamily/akshare)(?:/[^\s]+)?|'
                r'github\.com/quantdash-net/QuantDash/blob/main/SDK-NOTICE\.md|'
                r'pypi\.org/project/quantdash/[0-9]+(?:\.[0-9]+)+/)', url
            ) for url in refs)):
        raise ValueError(f'{label}: supplemental reference allowlist invalid')
    abstract_sha = digest(source['abstract'])
    pair_sha = digest(source['title'] + '\n' + source['abstract'])
    if source.get('abstract_sha256') != abstract_sha or source.get('title_abstract_sha256') != pair_sha:
        raise ValueError(f'{label}: supplemental title/abstract SHA-256 mismatch')
    manifest = {k: source[k] for k in TITLE_ABSTRACT_NEEDS}
    for key in ('input_type', 'writing_idea', 'capability_review_required'):
        if key in source: manifest[key] = source[key]
    manifest_sha = digest(json.dumps(manifest,
                                     ensure_ascii=False, sort_keys=True, separators=(',', ':')))
    return {'source_mode': TITLE_ABSTRACT_MODE, 'review_standard': TITLE_ABSTRACT_STANDARD,
            'source_abstract_sha256': abstract_sha, 'source_title_abstract_sha256': pair_sha,
            'source_manifest_sha256': manifest_sha}


def load_abstract_sources(path, date, used_titles=()):
    """Load only explicitly approved, new, Sheet2/CSDN/知乎 inputs."""
    if not path.exists():
        return []
    data = read_json(path)
    if (data.get('schema_version') != 1 or data.get('source_mode') != TITLE_ABSTRACT_MODE
            or data.get('schedule_bucket') != 'Sheet2' or not isinstance(data.get('records'), list)):
        raise ValueError('Invalid supplemental source file schema')
    if date_value(date) < date_value(data['not_before']):
        return []
    seen_ids, seen_titles = set(), set(used_titles)
    rows = []
    for row in data['records']:
        ident = abstract_identity(row)
        if row.get('input_type') == 'workbook-writing-idea':
            raise ValueError('Supplement JSON cannot impersonate an Excel row')
        if (row.get('review_status') not in ('eligible', 'hold') or row.get('schedule_bucket') != 'Sheet2'
                or row.get('platforms') != ['csdn', 'zhihu'] or row['id'] in seen_ids
                or row.get('title_key') != title_key(row['title'])):
            raise ValueError(f"{row['id']}: unauthorized or duplicate supplemental intake")
        seen_ids.add(row['id'])
        key = title_key(row['title'])
        if row['review_status'] != 'eligible' or key in seen_titles:
            continue
        seen_titles.add(key)
        rows.append({**row, 'sheet': 'Sheet2', 'row': None,
                     'source_key': 'Sheet2:title-abstract:' + ident['source_title_abstract_sha256']})
    return rows


def abstract_review_evidence(source, meta):
    """Require a separate editorial statement for every scope-related test."""
    evidence = meta.get('abstract_coverage')
    if (not isinstance(evidence, dict) or set(evidence) != TITLE_ABSTRACT_COVERAGE
            or any(not isinstance(v, str) or len(v.strip()) < 8 for v in evidence.values())
            or meta.get('evidence_scope_reviewed') is not True
            or meta.get('unsupported_claims_reviewed') is not True):
        raise ValueError('title-abstract: missing technical coverage and boundary review')
    capability_evidence = meta.get('capability_evidence', [])
    if source.get('capability_review_required'):
        if not isinstance(capability_evidence, list) or not capability_evidence:
            raise ValueError('Writing idea: verified API capability evidence is required')
        for item in capability_evidence:
            if (not isinstance(item, dict) or item.get('reference_url') not in source['references']
                    or item.get('status') != 'verified'
                    or any(not isinstance(item.get(k), str) or len(item[k].strip()) < 8
                           for k in ('claim', 'location', 'verification_notes'))):
                raise ValueError('Writing idea: incomplete or unverified API capability evidence')
    reviewed = {**abstract_identity(source), 'abstract_coverage': evidence,
                'evidence_scope_reviewed': True, 'unsupported_claims_reviewed': True}
    if source.get('capability_review_required') or 'capability_evidence' in meta:
        reviewed['capability_evidence'] = capability_evidence
    return reviewed


LAB_URL = re.compile(r'https://quantdash-marketlab\.pages\.dev/\?template=(?:average|volume|returns|drawdown|strategy|export|api)&utm_source=(?:csdn|zhihu|juejin|tencent)')


def verify_sdk_reference(aid, body):
    text = re.sub(r'^`{3}[^\n]*\n.*?^`{3}\s*$', '', body, flags=re.M | re.S)
    footer = re.split(r'^## \d+\. 参考[ \t]*$', text, flags=re.M)
    if (len(footer) != 2 or text.count(SDK_QUICKSTART) != 1
            or not re.search(r'^- \[[^\]\n]+\]\(' + re.escape(SDK_QUICKSTART) + r'\)[ \t]*$', footer[1], re.M)
            or re.search(r'pypi\.org/project/quantdash(?:/|\b)', text, re.I)):
        raise ValueError(f'{aid}: cite {SDK_QUICKSTART} once in 参考; keep QuantDash PyPI links internal')


def verify_lab_entry(aid, body, platform, review):
    host = 'quantdash-marketlab.pages.dev'
    source = 'tencent' if platform == 'tencent-cloud' else platform
    text = re.sub(r'^```[^\n]*\n.*?^```\s*$', '', body, flags=re.M | re.S).strip()
    reason = review.get('lab_omission_reason')
    if host not in text and isinstance(reason, str) and reason.strip():
        return
    last = text.splitlines()[-1] if text else ''
    link = re.fullmatch(r'- \[[^\]]+\]\((https://[^)]+)\)', last.strip())
    if (text.count(host) != 1 or not link or not LAB_URL.fullmatch(link[1])
            or not link[1].endswith('&utm_source=' + source)):
        raise ValueError(f'{aid}: check the final MarketLab template link for {source} or record lab_omission_reason when offline')


def verify_abstract_body(aid, body, source, headings, questions):
    """New originals keep the house format, without borrowing fiction as a source."""
    paragraphs = re.sub(r'^\x60\x60\x60[^\n]*\n.*?^\x60\x60\x60\s*$', '', body, flags=re.M | re.S)
    reference = re.search(r'^## \d+\. 参考\s*\n([\s\S]+)$', paragraphs, re.M)
    urls = re.findall(r'(?:https?://)[^\s)>、，。；]+', paragraphs)
    ref_urls = re.findall(r'(?:https?://)[^\s)>、，。；]+', reference.group(1)) if reference else []
    if (not body.startswith('**一句话回答：**') or len(headings) < 4
            or [int(n) for n, _ in headings] != list(range(1, len(headings) + 1))
            or not any('FAQ' in h for _, h in headings)
            or not any('小结' in h for _, h in headings) or headings[-1][1].strip() != '参考'
            or not 2 <= len(questions) <= 4
            or [int(n) for n in questions] != list(range(1, len(questions) + 1))
            or len(re.findall(r'^\*\*A：\*\*', body, re.M)) != len(questions)):
        raise ValueError(f'{aid}: title-abstract format/FAQ coverage failed')
    labs = [u for u in urls if LAB_URL.fullmatch(u)]
    technical = [u for u in urls if u not in labs]
    if (not 1 <= len(technical) <= 2 or urls != ref_urls or len(set(urls)) != len(urls)
            or set(technical) - set(source['references']) or len(labs) > 1
            or (labs and (urls[-1] != labs[0] or labs[0] not in paragraphs.strip().splitlines()[-1]))):
        raise ValueError(f'{aid}: title-abstract references must be in the verified list and final section')
    if not re.search(r'^\x60\x60\x60(?:python|bash)\n', body, re.M):
        raise ValueError(f'{aid}: title-abstract article needs a runnable technical example')
    if not re.search(r'不支持|未验证|仅支持|只支持|仅适用|不代表', paragraphs):
        raise ValueError(f'{aid}: title-abstract article needs a visible scope boundary')
    if re.search(r'已在实盘使用|保证实时|保证可用|百分之百准确|本文由\s*AI\s*生成|'
                 r'本文依据\s*QuantDash|\b免费额度\s*[0-9]|无(?:需|须)授权可用', paragraphs, re.I):
        raise ValueError(f'{aid}: unsupported claim in title-abstract article')


def date_value(value):
    return dt.date.fromisoformat(value).isoformat()


def account_id(platform, group):
    return ('tencent' if platform == 'tencent-cloud' else platform) + '_' + group.lower()


def article_id(date, slot, group, platform):
    return f'{date}_{slot.replace(":", "")}_{group}_{platform}'


def load_sources(book, include_used=False):
    import openpyxl
    wb = openpyxl.load_workbook(book, read_only=True, data_only=True)
    sources = {}
    try:
        for sheet in ('腾讯云', 'Sheet2'):
            ws = wb[sheet]
            head = next(ws.iter_rows(min_row=1, max_row=1, values_only=True))
            if len(head) < 9 or head[0] != '使用状态' or head[1] not in TITLE_HEADERS or head[8] not in ({'原文全文_1'} | IDEA_HEADERS):
                raise ValueError(f'{sheet}: unexpected source columns')
            mode_index = next((i for i, name in enumerate(head) if name == '输入模式'), None)
            rows = []
            for row_num, values in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
                original_used = values[0] == 1 or str(values[0]).strip() == '1'
                if original_used and not include_used:
                    continue
                title = str(values[1] or '').strip()
                body = str(values[8] or '').strip()
                if not title or not body:
                    continue
                row_mode = str(values[mode_index] or '').strip() if mode_index is not None else ''
                if row_mode and row_mode not in ('文章思路', 'writing-idea', 'title-abstract', '参考全文', 'full-text'):
                    raise ValueError(f'{sheet}:{row_num}: unknown input mode {row_mode}')
                is_idea = row_mode in ('文章思路', 'writing-idea', 'title-abstract') or (not row_mode and head[8] in IDEA_HEADERS)
                if is_idea:
                    idea = {'id': f'xlsx-{sheet}-{row_num}', 'title': title, 'abstract': body,
                            'writing_idea': body, 'input_type': 'workbook-writing-idea',
                            'source_document': 'data/source_articles.xlsx', 'source_line': row_num,
                            'reference_article_status': 'missing', 'source_mode': TITLE_ABSTRACT_MODE,
                            'sheet': sheet, 'row': row_num, 'original_used': original_used,
                            'supported': '须逐项依据官方接口文档和对应版本源码核验，文章思路本身不证明功能存在。',
                            'forbidden': '禁止编造接口、参数、覆盖、额度、实测和收益；不支持的需求须明确说明。',
                            'references': list(DEFAULT_TECHNICAL_REFERENCES),
                            'capability_review_required': True}
                    idea['abstract_sha256'] = digest(body)
                    idea['title_abstract_sha256'] = digest(title + '\n' + body)
                    abstract_identity(idea)
                    idea['source_key'] = sheet + ':writing-idea:' + idea['title_abstract_sha256']
                    rows.append(idea)
                    continue
                sha = str(values[7] or '').strip() or digest(body)
                rows.append({'sheet': sheet, 'row': row_num, 'source_key': sheet + ':' + sha,
                             'original_used': original_used,
                             'source_sha256': sha, 'body_sha256': digest(body),
                             'title': title, 'body_markdown': body})
            sources[sheet] = rows
    finally:
        wb.close()
    return sources


def build_plan(date, cfg, sources, used, test=False):
    date = date_value(date)
    disabled = set(cfg.get('disabled_platforms', []))
    groups = {g: [p for p in platforms if p not in disabled]
              for g, platforms in cfg['groups'].items()}
    groups = {g: platforms for g, platforms in groups.items() if platforms}
    needed = len(groups) * len(cfg['publish_slots'])
    queues = {}
    for sheet in ('腾讯云', 'Sheet2'):
        seen = set(used)
        seen_titles = set()
        queue = []
        for source in sources[sheet]:
            title = title_key(source['title'])
            if source['source_key'] not in seen and title not in seen_titles:
                queue.append(source)
                seen.add(source['source_key'])
                seen_titles.add(title)
        if len(queue) < needed:
            raise ValueError(f'{sheet}: only {len(queue)} eligible sources; need {needed}; no reuse')
        queues[sheet] = queue
    # Select both complete queues before interleaving assignments. Otherwise an
    # early Tencent choice can consume a title needed later by scarce Sheet2.
    # Keep Sheet2 order, skipping a title only when Tencent needs it to retain
    # its own required supply. Each queue is already unique by normalized title.
    tencent_titles = {title_key(source['title']) for source in queues['腾讯云']}
    shared_sources, reserved_titles = [], set()
    for source in queues['Sheet2']:
        title = title_key(source['title'])
        if len(tencent_titles - reserved_titles - {title}) < needed:
            continue
        shared_sources.append(source)
        reserved_titles.add(title)
        if len(shared_sources) == needed:
            break
    if len(shared_sources) != needed:
        raise ValueError('Sheet2: exhausted sources after cross-sheet title deduplication; no reuse')
    tencent_sources = [source for source in queues['腾讯云']
                       if title_key(source['title']) not in reserved_titles][:needed]
    shared_queue, tencent_queue = iter(shared_sources), iter(tencent_sources)
    assignments, inputs, articles = [], {}, []

    for slot in cfg['publish_slots']:
        for group, platforms in groups.items():
            shared = next(shared_queue)
            tencent = next(tencent_queue)
            for source in (shared, tencent):
                inputs[source['source_key']] = source
            assignments.append({'group': group, 'slot': slot,
                                'sources': {'default': shared['source_key'], 'tencent-cloud': tencent['source_key']}})
            for platform in platforms:
                source = tencent if platform == 'tencent-cloud' else shared
                article = {'article_id': article_id(date, slot, group, platform),
                           'group': group, 'slot': slot, 'platform': platform,
                           'account_id': account_id(platform, group),
                           'source_key': source['source_key'], 'source_row': source['row'],
                           'source_sheet': source['sheet'], 'source_title': source['title']}
                if source.get('source_mode') == TITLE_ABSTRACT_MODE:
                    if (source['sheet'] != ('腾讯云' if platform == 'tencent-cloud' else 'Sheet2')
                            or (platform == 'tencent-cloud' and source.get('input_type') != 'workbook-writing-idea')):
                        raise ValueError('title-abstract cannot change the existing platform routing')
                    article.update(source_mode=TITLE_ABSTRACT_MODE, source_idea_id=source['id'],
                                   source_document=source['source_document'], source_line=source['source_line'])
                articles.append(article)
    count = sum(len(platforms) for platforms in groups.values()) * len(cfg['publish_slots'])
    if len(articles) != count:
        raise ValueError(f'Expected {count} articles, got {len(articles)}')
    return {'date': date, 'kind': 'test' if test else 'daily', 'expected_articles': count,
            'timezone': cfg['timezone'], 'assignments': assignments, 'articles': articles}, inputs


def collect_source_usage(root, legacy):
    used = set(legacy.get('source_keys', []))
    titles = set()
    ledger = root / 'data/source_usage.json'
    if ledger.exists():
        for row in read_json(ledger).get('records', []):
            if row.get('used'):
                used.add(row['source_key'])
                titles.add(title_key(row['title']))
    for file in sorted((root / 'output').rglob('plan.json')):
        if 'preview' in file.relative_to(root / 'output').parts:
            continue
        plan = read_json(file)
        used.update(a['source_key'] for a in plan['articles'])
        titles.update(title_key(a['source_title']) for a in plan['articles'] if a.get('source_title'))
    book = root / 'data/source_articles.xlsx'
    if book.exists():
        all_sources = load_sources(book, include_used=True)
        for rows in all_sources.values():
            for source in rows:
                if source.get('original_used') or source['source_key'] in used:
                    used.add(source['source_key'])
                    titles.add(title_key(source['title']))
        for rows in all_sources.values():
            used.update(a['source_key'] for a in rows if title_key(a['title']) in titles)
    return used, titles


def collect_used(root, legacy):
    return collect_source_usage(root, legacy)[0]


def import_history(root, source_csv):
    """Reconcile delivered sources without modifying the original workbook."""
    import openpyxl
    with Path(source_csv).open(encoding='utf-8-sig', newline='') as handle:
        records = list(csv.DictReader(handle))
    wb = openpyxl.load_workbook(root / 'data/source_articles.xlsx', read_only=True, data_only=True)
    try:
        cells = {s: list(wb[s].iter_rows(values_only=True)) for s in ('腾讯云', 'Sheet2')}
        keys = []
        for record in records:
            sheet, number, sha = record['工作表'], int(record['Excel行号']), record['哈希'].strip()
            if sheet not in cells or number < 2 or number > len(cells[sheet]):
                raise ValueError('Legacy history references a missing source row')
            source = cells[sheet][number - 1]
            expected = str(source[7] or '').strip() or digest(str(source[8] or '').strip())
            if sha != expected:
                raise ValueError(f'Legacy source hash mismatch: {sheet} row {number}')
            keys.append(sheet + ':' + sha)
    finally:
        wb.close()
    prior = read_json(root / 'data/legacy_usage.json')
    prior['source_keys'] = sorted(set(prior.get('source_keys', [])) | set(keys))
    prior['complete'] = True
    prior['note'] = '已核对DOT截至2026-12-06的25条交付记录，加上原Excel A=1的已用记录；正式切换时须刷新新增交付。发布状态另存旧台账，不把交付当作已发布。'
    prior['verified_records'] = len(records)
    write_json(root / 'data/legacy_usage.json', prior)
    cfg = read_json(root / 'config/workflow.json')
    cfg['history_migrated'] = True
    write_json(root / 'config/workflow.json', cfg)
    return {'status': 'history_imported', 'verified_records': len(records), 'unique_source_keys': len(set(keys))}


def batch_directory(root, date, batch=None):
    day = root / 'output' / date_value(date)
    if batch:
        if not re.fullmatch(r'test-\d{6}', batch):
            raise ValueError('Invalid test batch id')
        return day / batch
    return day


def prepare(root, date, preview=False, batch=None):
    date = date_value(date)
    day = batch_directory(root, date, batch)
    if (day / 'plan.json').exists():
        return {'status': 'restored_existing_plan', 'file': str(day / 'plan.json')}
    cfg = read_json(root / 'config/workflow.json')
    if batch:
        cfg = {**cfg, 'publish_slots': [batch]}
    legacy = read_json(root / 'data/legacy_usage.json')
    if not preview and not (cfg['history_migrated'] and legacy.get('complete')):
        raise ValueError('Legacy history not migrated; use --preview for a non-reserving proposal')
    sources = load_sources(root / 'data/source_articles.xlsx')
    used, used_titles = collect_source_usage(root, legacy)
    if not batch:
        sources['Sheet2'].extend(load_abstract_sources(root / 'data/title_abstract_sources.json', date, used_titles))
    plan, inputs = build_plan(date, cfg, sources, used, test=bool(batch))
    out = day / ('preview' if preview else '')
    write_json(out / 'plan.json', plan)
    write_json(out / 'inputs.json', inputs)
    return {'status': 'preview_only' if preview else 'planned', 'date': date,
            'articles': len(plan['articles']), 'source_records': len(inputs), 'directory': str(out)}


def validate_articles(plan, value, disabled_platforms=()):
    articles = value.get('articles', []) if isinstance(value, dict) else value
    expected = {a['article_id']: a for a in plan['articles']}
    count = plan.get('expected_articles', 14 if plan.get('kind') == 'test' else 28)
    if len(expected) != count or len(articles) != count:
        raise ValueError(f'This plan must contain exactly {count} articles')
    indexed, hashes = {}, set()
    for a in articles:
        aid = a.get('article_id')
        if aid not in expected or aid in indexed:
            raise ValueError(f'Unknown or duplicate article_id: {aid}')
        for field in ('title', 'summary', 'body_markdown'):
            if not isinstance(a.get(field), str) or not a[field].strip():
                raise ValueError(f'{aid}: empty {field}')
        if (expected[aid]['platform'] == 'juejin' and 'juejin' not in disabled_platforms
                and len(a['summary'].strip()) < 50):
            raise ValueError(f'{aid}: Juejin summary must contain at least 50 characters')
        body = a['body_markdown'].strip()
        if len(body) < 1000 or len(a['summary']) > 200 or not 8 <= len(a['title']) <= 80:
            raise ValueError(f'{aid}: invalid title, summary or body length')
        fence = re.findall(r'^\s*(`{3,}|~{3,})', body, re.M)
        if len(fence) % 2:
            raise ValueError(f'{aid}: unclosed fenced code')
        if re.search(r'\b(?:TODO|TBD|PLACEHOLDER)\b|待补充正文|此处填写正文', body, re.I):
            raise ValueError(f'{aid}: placeholder content')
        # Only deployment data from the plan can select an account or platform.
        article = {**a, **expected[aid]}
        for provenance in ('source_mode', 'source_idea_id', 'source_document', 'source_line'):
            if provenance not in expected[aid]:
                article.pop(provenance, None)
        article['content_sha256'] = digest(a['title'].strip() + '\n' + body)
        if article['content_sha256'] in hashes:
            raise ValueError(f'{aid}: duplicate title and body')
        hashes.add(article['content_sha256'])
        indexed[aid] = article
    return [indexed[a['article_id']] for a in plan['articles']]


def displayed_source(article):
    if article.get('source_mode') == TITLE_ABSTRACT_MODE and article.get('source_row') is None:
        return (f"来源：Sheet2 补充选题 {article['source_document']} "
                f"{article['source_idea_id']}（第{article['source_line']}行）｜{article['source_title']}")
    return f"来源：{article['source_sheet']} 第{article['source_row']}行｜{article['source_title']}"


def markdown(date, articles):
    result = [f'# QuantDash {date} 文章合稿', '', f'时区：Asia/Shanghai；共{len(articles)}篇。发布状态见同目录 receipts/，合稿生成不代表已经提交。', '']
    for group in 'ABCD':
        result += [f'## {group}组', '']
        slots = list(dict.fromkeys(a['slot'] for a in articles))
        for number, slot in enumerate(slots, 1):
            result += [f'### 第{number}篇 · {slot}', '']
            for a in articles:
                if a['group'] != group or a['slot'] != slot:
                    continue
                result += [f'<!-- article:{a["article_id"]} -->', f'#### {NAMES[a["platform"]]}', '',
                           displayed_source(a), '',
                           f'标题：{a["title"]}', '', f'摘要：{a["summary"]}', '', '正文：', '', combined_body(a['body_markdown']), '', '---', '']
    return '\n'.join(result)


def combined_body(body):
    """Keep group headings above article headings, preserving code verbatim."""
    lines, fence = [], None
    for line in body.strip().splitlines():
        marker = re.match(r'^\s*(`{3,}|~{3,})', line)
        if marker:
            kind = marker.group(1)[0]
            if fence is None:
                fence = kind
            elif fence == kind:
                fence = None
        if fence is None and not marker:
            heading = re.match(r'^(#{1,6})\s+(.*)$', line)
            if heading:
                line = '#' * min(6, len(heading.group(1)) + 3) + ' ' + heading.group(2)
        lines.append(line)
    return '\n'.join(lines)


def render(root, date, batch=None):
    day = batch_directory(root, date, batch)
    plan = read_json(day / 'plan.json')
    articles = validate_articles(plan, read_json(day / 'articles.json'))
    verify_content_review(root, day, date, articles)
    write_json(day / 'validated.json', {'date': date, 'articles': articles})
    (day / 'articles.md').write_text(markdown(date, articles), encoding='utf-8')
    return {'status': 'rendered', 'articles': len(articles), 'file': str(day / 'articles.md')}


def verify_content_review(root, day, date, articles):
    """Require a hash-bound editorial review for new content; preserve archived batches."""
    policy = read_json(root / 'config/workflow.json').get('content_quality', {})
    if not policy.get('required_from') or date < policy['required_from']:
        if any(a.get('source_mode') == TITLE_ABSTRACT_MODE for a in articles):
            raise ValueError('title-abstract cannot proceed without the configured content gate')
        return
    report = read_json(day / 'quality-review.json')
    if report.get('standard') != policy['standard'] or report.get('status') != 'passed':
        raise ValueError('Content review does not match the approved writing standard')
    inputs = read_json(day / 'inputs.json')
    reviews = {r['article_id']: r for r in report.get('reviews', [])}
    if len(reviews) != len(articles):
        raise ValueError('Content review must cover every article')
    for article in articles:
        aid = article['article_id']
        review = reviews.get(aid, {})
        source = inputs[article['source_key']]
        body = article['body_markdown']
        source_mode = source.get('source_mode')
        technical_body = body
        if date >= '2026-12-20' and ('skillhub.cn' in body.lower() or 'clawhub.ai' in body.lower() or review.get('skill_link')):
            try:
                import skill_links
            except ModuleNotFoundError:
                from scripts import skill_links
            technical_body = skill_links.strip(body)
            state = report.get('skill_check') or {}
            if not state.get('checked_at'):
                raise ValueError(f'{aid}: missing SkillHub verification')
            expected_body, selected = skill_links.footer(article['title'], technical_body, article['platform'], state)
            if not selected or selected != review.get('skill_link') or body != expected_body:
                raise ValueError(f'{aid}: unexpected SkillHub link')
        if date >= '2026-12-19':
            verify_sdk_reference(aid, body)
            verify_lab_entry(aid, body, article['platform'], review)
            if date >= '2026-12-20' and review.get('lab_omission_reason'):
                check = review.get('lab_check') or {}
                if (check.get('status') != 'offline' or not check.get('checked_at')
                        or not LAB_URL.fullmatch(check.get('url', ''))
                        or 'quantdash-marketlab.pages.dev' in body):
                    raise ValueError(f'{aid}: run checkpoint_content.py; local proxy errors cannot omit MarketLab')
        questions = re.findall(r'^\*\*Q：(\d+)\. .+?\*\*\n\n\*\*A：\*\* .+', body, re.M)
        headings = re.findall(r'^## (\d+)\. (.+)$', body, re.M)
        if (review.get('content_sha256') != article['content_sha256']
                or review.get('editorial_status') != 'passed'
                or not review.get('coverage') or not review.get('technical_notes')):
            raise ValueError(f'{aid}: missing or stale editorial coverage review')
        if source_mode == TITLE_ABSTRACT_MODE:
            workbook_idea = source.get('input_type') == 'workbook-writing-idea'
            expected_sheet = source.get('sheet', 'Sheet2')
            expected_row = source['row'] if workbook_idea else None
            expected_key = (expected_sheet + ':writing-idea:' if workbook_idea else 'Sheet2:title-abstract:') + source['title_abstract_sha256']
            allowed_platforms = ('tencent-cloud',) if expected_sheet == '腾讯云' else ('csdn', 'zhihu')
            if (article.get('source_mode') != TITLE_ABSTRACT_MODE
                    or article.get('source_sheet') != expected_sheet or article.get('source_row') != expected_row
                    or article.get('platform') not in allowed_platforms
                    or article.get('source_idea_id') != source['id']
                    or article.get('source_title') != source['title']
                    or article.get('source_document') != source['source_document']
                    or article.get('source_line') != source['source_line']
                    or article['source_key'] != expected_key):
                raise ValueError(f'{aid}: title/idea plan and input provenance differ')
            evidence = abstract_review_evidence(source, review)
            if (any(review.get(k) != v for k, v in evidence.items())
                    or MISSING_FULL_TEXT_FIELDS.intersection(review)):
                raise ValueError(f'{aid}: title-abstract review digest missing or stale')
            public_source = source
            if date >= '2026-12-19' and SDK_QUICKSTART not in source['references']:
                public_source = {**source, 'references': [*source['references'], SDK_QUICKSTART]}
            verify_abstract_body(aid, technical_body, public_source, headings, questions)
        else:
            if (source_mode not in (None, 'full-text') or article.get('source_mode') == TITLE_ABSTRACT_MODE
                    or (review.get('source_body_sha256') != digest(source['body_markdown']))):
                raise ValueError(f'{aid}: missing or stale editorial coverage review')
            expected_faq = len(source_faq_questions(source['body_markdown']))
            if (not body.startswith('**一句话回答：**')
                    or [int(n) for n, _ in headings] != list(range(1, len(headings) + 1))
                    or not all(any(token in title for _, title in headings)
                               for token in (('FAQ', '小结', '参考') if expected_faq else ('小结', '参考')))
                    or [int(n) for n in questions] != list(range(1, expected_faq + 1))
                    or len(re.findall(r'^\*\*A：\*\*', body, re.M)) != expected_faq):
                raise ValueError(f'{aid}: incomplete structure or FAQ coverage')
            if len(body) < len(source['body_markdown']) * 0.9:
                raise ValueError(f'{aid}: source has been substantially compressed; review required')
        if re.search(r'原文|原作者|原测试|改编|母稿|采集|AlphaFeed|alphafeed|ALPHAFEED|Starter', body):
            raise ValueError(f'{aid}: editorial or obsolete product text remains')
        blocks = re.findall(r'^```([^\n]*)\n(.*?)^```\s*$', body, re.M | re.S)
        for language, code in blocks:
            if language == 'python':
                ast.parse(code)
            elif language == 'json':
                json.loads(code)
            elif language not in ('bash','text'):
                raise ValueError(f'{aid}: unsupported or unspecified code language')


@contextlib.contextmanager
def ssh_files():
    with tempfile.TemporaryDirectory(prefix='quantdash-ssh-') as folder:
        folder = Path(folder)
        identity = os.getenv('PUBLISH_SSH_IDENTITY_FILE', '')
        if not identity:
            encoded = os.environ.get('PUBLISH_SSH_PRIVATE_KEY_B64')
            if not encoded:
                raise ValueError('Missing protected SSH identity configuration')
            key = folder / 'identity'
            key.write_bytes(base64.b64decode(encoded, validate=True))
            key.chmod(0o600)
            identity = str(key)
        known = os.environ.get('PUBLISH_SSH_KNOWN_HOSTS_FILE', '')
        if not known:
            value = os.environ.get('PUBLISH_SSH_KNOWN_HOSTS')
            if not value:
                raise ValueError('Missing pinned SSH host key configuration')
            hostfile = folder / 'known_hosts'
            hostfile.write_text(value.rstrip() + '\n')
            known = str(hostfile)
        yield identity, known


def ssh_command(identity, known, host, user, port, command):
    ssh = ['ssh', '-o', 'BatchMode=yes', '-o', 'IdentitiesOnly=yes', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'ClearAllForwardings=yes', '-o', 'ConnectTimeout=10', '-o', f'UserKnownHostsFile={known}']
    alias = os.getenv('PUBLISH_SSH_HOST_KEY_ALIAS', '')
    if alias:
        if not re.fullmatch(r'[A-Za-z0-9.-]+', alias):
            raise ValueError('Invalid pinned SSH host alias')
        ssh += ['-o', f'HostKeyAlias={alias}']
    use_proxy = os.getenv('PUBLISH_SSH_USE_VPN_PROXY', 'false').lower()
    if use_proxy not in ('true', 'false'):
        raise ValueError('PUBLISH_SSH_USE_VPN_PROXY must be true or false')
    if use_proxy == 'true':
        socat = shutil.which('socat')
        if not socat:
            raise ValueError('socat is required for the configured Cloud VPN TCP proxy')
        # The managed proxy enforces the VPN destination grant. Never use HTTP's
        # public-internet listener to tunnel around that policy.
        proxy = shlex.join([socat, '-', 'PROXY:proxy:%h:%p,proxyport=8088,resolve=0'])
        ssh += ['-o', f'ProxyCommand={proxy}']
    return ssh + ['-i', identity, '-p', port, f'{user}@{host}', command]


def select_publication_articles(articles, slot, article_ids=None):
    """Narrow a fully validated batch without adding accounts or crossing slots."""
    if article_ids is None:
        return articles
    allowed = {a['article_id'] for a in articles if a['slot'] == slot}
    if (not article_ids or len(article_ids) != len(set(article_ids))
            or not set(article_ids).issubset(allowed)):
        raise ValueError('Selected article IDs must be unique members of this authorized slot')
    selected = set(article_ids)
    return [a for a in articles if a['article_id'] in selected]


def publish(root, date, slot, commit=False, batch=None, revision=None, article_ids=None):
    cfg = read_json(root / 'config/workflow.json')
    if slot not in cfg['publish_slots'] and slot != batch:
        raise ValueError('Invalid slot')
    required = ('production_enabled', 'history_migrated', 'legacy_schedules_cut_over',
                'cloud_schedule_verified', 'cloud_ssh_verified')
    test_authorized = batch and cfg.get('authorized_test_batch') == {'date': date, 'batch': batch}
    recurring = cfg.get('recurring_authorization', {})
    recurring_authorized = (not batch and recurring.get('enabled') is True
                            and date >= recurring.get('start_date', '9999-12-31')
                            and recurring.get('timezone') == cfg['timezone']
                            and recurring.get('groups') == cfg['groups']
                            and recurring.get('slots') == cfg['publish_slots'])
    if commit and batch and not test_authorized:
        raise ValueError('This one-time test batch is not authorized')
    gates = required[1:] if recurring_authorized else required
    if commit and not batch and not all(cfg.get(k) for k in gates):
        raise ValueError('Production prerequisites incomplete: ' + ', '.join(k for k in gates if not cfg.get(k)))
    day = batch_directory(root, date, batch)
    original_day = day
    if revision:
        if not batch or not re.fullmatch(r'\d{4}-\d{2}-\d{2}-r[1-9]\d*', revision):
            raise ValueError('Invalid revision for one-time batch')
        day = day / 'revisions' / revision
    # Revalidate source text each time; never trust a stale validated.json.
    articles = validate_articles(read_json(day / 'plan.json'), read_json(day / 'articles.json'), cfg.get('disabled_platforms', []))
    verify_content_review(root, day, date, articles)
    if recurring_authorized:
        expected_ids = {article_id(date, s, g, platform)
                        for s in cfg['publish_slots'] for g, platforms in cfg['groups'].items()
                        for platform in platforms}
        if ({a['article_id'] for a in articles} != expected_ids
                or any(a['account_id'] != account_id(a['platform'], a['group']) for a in articles)):
            raise ValueError('Daily plan differs from the exact recurring publication authorization')
    if revision:
        authorization = read_json(day / 'revision-manifest.json')
        authorized_ids = authorization.get('authorized_article_ids', [])
        hashes = authorization.get('approved_content_hashes', {})
        if (authorization.get('publication_authorized') is not True
                or authorization.get('revision_id') != revision
                or authorization.get('batch_date') != date
                or authorization.get('batch') != batch or not authorized_ids
                or len(set(authorized_ids)) != len(authorized_ids)
                or not set(authorized_ids).issubset({a['article_id'] for a in articles})):
            raise ValueError('Explicit revision publication authorization does not match')
        articles = [a for a in articles if a['article_id'] in authorized_ids]
        for article in articles:
            aid = article['article_id']
            if hashes.get(aid) != article['content_sha256']:
                raise ValueError(f'{aid}: revision content differs from approved hash')
            prior = read_json(original_day / 'final-receipts' / (aid + '.json'))
            if prior.get('status') not in ('failed', 'draft') or prior.get('final_button_clicked') is not False:
                raise ValueError(f'{aid}: predecessor was submitted or uncertain; query only')
    # Selection follows full content, daily authorization and revision validation.
    # A subset cannot replace the required complete daily plan or bypass pauses.
    articles = select_publication_articles(articles, slot, article_ids)
    receipts, active = [], []
    for article in articles:
        if article['slot'] != slot:
            continue
        if article['platform'] in cfg.get('disabled_platforms', []):
            receipt = {'article_id': article['article_id'], 'status': 'platform_disabled',
                       'detail': '用户已停用该平台；不创建草稿、不提交，历史收据保留。',
                       'checked_at': dt.datetime.now(dt.timezone.utc).isoformat()}
            write_json(day / 'policy-skips' / (article['article_id'] + '.json'), receipt)
            receipts.append(receipt)
        else:
            active.append(article)
    result = {'date': date, 'slot': slot, 'commit': commit, 'revision_id': revision, 'receipts': receipts}
    if not active:
        return result
    host = os.getenv('PUBLISH_SSH_HOST', '111.229.157.34')
    user = os.getenv('PUBLISH_SSH_USER', 'ubuntu')
    port = os.getenv('PUBLISH_SSH_PORT', '22')
    if not re.fullmatch(r'[A-Za-z0-9.-]+', host) or not re.fullmatch(r'[a-z_][a-z0-9_-]*', user) or not port.isdigit():
        raise ValueError('Invalid SSH destination')
    bridge = (root / 'scripts/remote_bridge.py').read_text()
    command = shlex.join([cfg['remote_python'], '-c', bridge])
    with ssh_files() as (identity, known):
        ssh = ssh_command(identity, known, host, user, port, command)
        for article in active:
            pause_file = root / 'config/account-pauses.json'
            pauses = read_json(pause_file).get('accounts', {}) if pause_file.exists() else {}
            paused = pauses.get(article['account_id'], {})
            if paused.get('publication_blocked') is True:
                receipt = {'article_id': article['article_id'], 'status': 'account_paused',
                           'detail': paused.get('reason', 'Account paused after platform rejection'),
                           'checked_at': dt.datetime.now(dt.timezone.utc).isoformat()}
                write_json(day / 'receipts' / (article['article_id'] + '.json'), receipt)
                receipts.append(receipt)
                continue
            payload = {'article': article, 'date': date, 'slot': slot, 'commit': commit, 'remote_root': cfg['remote_root']}
            if revision:
                payload['revision_id'] = revision
            try:
                proc = subprocess.run(ssh, input=json.dumps(payload, ensure_ascii=False), text=True,
                                      capture_output=True, timeout=600)
                if proc.returncode:
                    receipt = {'article_id': article['article_id'], 'status': 'failed_or_unknown',
                               'exit_code': proc.returncode, 'detail': proc.stderr[-1800:]}
                else:
                    receipt = json.loads(proc.stdout)
            except (subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
                receipt = {'article_id': article['article_id'], 'status': 'unknown', 'detail': type(exc).__name__}
            # A timeout is never an instruction to repeat a final click.
            receipt['checked_at'] = dt.datetime.now(dt.timezone.utc).isoformat()
            write_json(day / 'receipts' / (article['article_id'] + '.json'), receipt)
            receipts.append(receipt)
    return result


def query(root, date, slot, batch=None):
    cfg = read_json(root/'config/workflow.json')
    day = batch_directory(root,date,batch)
    articles = [a for a in read_json(day/'plan.json')['articles']
                if a['slot'] == slot and a['platform'] not in cfg.get('disabled_platforms',[])]
    command = shlex.join([cfg['remote_python'],'-c',(root/'scripts/remote_query.py').read_text()])
    with ssh_files() as (identity,known):
        ssh = ssh_command(identity,known,os.getenv('PUBLISH_SSH_HOST','111.229.157.34'),
                          os.getenv('PUBLISH_SSH_USER','ubuntu'),os.getenv('PUBLISH_SSH_PORT','22'),command)
        proc = subprocess.run(ssh,input=json.dumps({'date':date,'slot':slot,'articles':articles}),
                              text=True,capture_output=True,timeout=1800)
    if proc.returncode:
        raise RuntimeError('Receipt query failed: '+proc.stderr[-1800:])
    result = json.loads(proc.stdout)
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    write_json(day/'publication-evidence'/('query-'+stamp+'.json'),result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=ROOT)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('inspect-sources')
    imp = sub.add_parser('import-history')
    imp.add_argument('--csv', type=Path, required=True)
    prep = sub.add_parser('prepare')
    prep.add_argument('--date', required=True, type=date_value)
    prep.add_argument('--preview', action='store_true')
    prep.add_argument('--batch')
    rend = sub.add_parser('render')
    rend.add_argument('--date', required=True, type=date_value)
    rend.add_argument('--batch')
    pub = sub.add_parser('publish')
    pub.add_argument('--date', required=True, type=date_value)
    pub.add_argument('--slot', required=True)
    pub.add_argument('--batch')
    pub.add_argument('--commit', action='store_true')
    pub.add_argument('--revision')
    pub.add_argument('--article-id', action='append', dest='article_ids',
                     help='Only process these IDs after validating the full batch; may repeat')
    qry = sub.add_parser('query')
    qry.add_argument('--date', required=True, type=date_value)
    qry.add_argument('--slot', required=True)
    qry.add_argument('--batch')
    args = parser.parse_args()
    if args.command == 'inspect-sources':
        result = {k: {'eligible_before_history': len(v), 'first_row': v[0]['row'] if v else None}
                  for k, v in load_sources(args.root / 'data/source_articles.xlsx').items()}
    elif args.command == 'import-history':
        result = import_history(args.root, args.csv)
    elif args.command == 'prepare':
        result = prepare(args.root, args.date, args.preview, args.batch)
    elif args.command == 'render':
        result = render(args.root, args.date, args.batch)
    elif args.command == 'query':
        result = query(args.root, args.date, args.slot, args.batch)
    else:
        result = publish(args.root, args.date, args.slot, args.commit, args.batch, args.revision, args.article_ids)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
