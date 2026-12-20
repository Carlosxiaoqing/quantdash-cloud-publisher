"""Public SkillHub verification and deterministic article footers."""
import concurrent.futures
import datetime as dt
import http.client
import json
import re
import urllib.request

OWNER = 'user_4b50b63b'
VERSION = '0.1.0'  # Legacy checkpoint format, independent of published versions.
CATALOG = 'https://raw.githubusercontent.com/quantdash-net/quantdash-skills/main/channels.json'
API = 'https://api.skillhub.cn/api/'
SEARCH = API + 'skills?page=1&pageSize=24&keyword=QuantDash'
# Require a specific title intent and separate evidence in the article.
RULES = {
    'stock-quotes': ('A股港股美股行情快照',
        r'实时行情|行情快照|股票快照|实时报价|盘中行情|实时股价|盘中报价',
        r'最新价|涨跌幅|盘口|成交量|成交额|最新报价|行情快照'),
    'market-report': ('A股自选股每日复盘',
        r'自选股|A股|沪深', r'复盘|日报|收盘报告|每日总结'),
    'screen-premarket-stocks': ('A股盘前量化筛选',
        r'盘前|开盘前', r'选股|筛选|候选股|初筛|股票池'),
    'akshare-migration': ('AKShare 接口扫描与迁移',
        r'akshare', r'迁移|替换|兼容|接口扫描|改造|切换数据源'),
    'download-market-data': ('股票历史行情批量下载',
        r'历史行情|历史数据|日线|K线|历史股价', r'下载|入库|落库|归档|导出|批量拉取'),
    'stock-analysis': ('个股趋势分析', r'个股|单只股票|单股', r'趋势|均线|量价|技术分析'),
    'stock-comparison': ('多股收益对比', r'多股|多只股票|两只股票|股票池|多标的', r'对比|比较|相对收益|收益排名'),
    'market-overview': ('市场涨跌概览', r'全市场|市场宽度|股票池|沪深|A股|美股|港股', r'涨跌分布|涨跌家数|上涨家数|下跌家数|涨跌比|涨跌统计'),
    'etf-research': ('ETF 回撤研究', r'ETF', r'回撤|波动率|相对收益|走势对比|收益对比'),
    'minute-research': ('盘中分钟研究', r'分钟线|分钟K线|分钟行情|分时行情|分钟级', r'盘中|早盘|尾盘|成交量|量价|日内|时段分析'),
    'data-quality': ('行情数据质检', r'行情|股价|K线|日线|日K|股票数据', r'质检|质量检查|数据质量|重复时间|缺行|查重|异常价格|价格异常|缺失检测|清洗|复权一致性'),
    'build-stock-database': ('股票行情建库', r'股票|行情|K线|日线', r'建库|SQLite|表结构|数据库设计|增量写入'),
}
LINES = {key: f'- [体验 Skill · {label}](https://skillhub.cn/skills/{OWNER}/quantdash-{key})'
         for key, (label, _, _) in RULES.items()}


CLAW = {key: f'- [体验 Skill · {label}](https://clawhub.ai/quantdash-net/quantdash-{key})'
        for key, (label, _, _) in RULES.items()}
FOOTERS = set(LINES.values()) | set(CLAW.values())


def match(title, body):
    prose = re.sub(r'^```.*?^```[ \t]*$', '', body, flags=re.M | re.S)
    prose = re.split(r'^## .*?(?:FAQ|参考|常见问题)', prose, maxsplit=1, flags=re.M)[0]
    if re.search('不能|不该|不要|禁止|不可|不支持|误用|防止|避免', title):
        return None
    if re.search(r'加密货币|期货|数字货币|比特币|外汇|基金净值|天气|气象|气温', title):
        return None
    prose = re.sub(r'^# .*$', '', prose, flags=re.M)
    hits = []
    for key, (_, subject, action) in RULES.items():
        if not re.search(subject, title, re.I) or not re.search(action, prose, re.I):
            continue
        if key == 'stock-quotes':
            if not re.search(r'股票|自选股|A股|美股|港股|个股|沪深', title + prose[:600], re.I):
                continue
        elif not re.search(action, title, re.I) or not re.search(subject, prose, re.I):
            continue
        if key in ('market-report', 'screen-premarket-stocks'):
            if re.search('美股|港股|期货|加密', title) or not re.search('A股|沪深|沪市|深市', title + prose, re.I):
                continue
        if key == 'download-market-data':
            if not re.search('批量|多只|全市场|多股|股票池|多标的', title + prose[:600]):
                continue
            if not re.search(r'股票|个股|A股|美股|港股|沪深|K线|日线', title + prose[:600], re.I):
                continue
        if key == 'minute-research' and not re.search(r'A股|沪深|沪市|深市', title + prose, re.I):
            continue
        if key == 'minute-research' and re.search('港股|美股', title):
            continue
        hits.append(key)
    return hits[0] if len(hits) == 1 else None


def fetch(url):
    try:
        request = urllib.request.Request(url, headers={'Cache-Control': 'no-cache'})
        with urllib.request.urlopen(request, timeout=12) as response:
            if response.status == 200 and response.url == url:
                return json.load(response)
    except (OSError, ValueError, http.client.HTTPException):
        pass
    return None


def identity(namespace, slug):
    return (isinstance(namespace, dict) and namespace.get('handle') == OWNER
            and namespace.get('publicSlug') == slug)


def allowed(obj):
    return (isinstance(obj, dict) and not obj.get('deletedAt') and not obj.get('hidden')
            and all(str(obj[k]).lower() in ('approved', 'published', 'active', 'passed', 'public')
                    for k in ('reviewStatus', 'auditStatus', 'status', 'moderationStatus') if k in obj))


def probe(versions=None):
    result = dict.fromkeys(RULES, 'unverified')
    search = fetch(SEARCH)
    try:
        rows = search['data']['skills']
    except (KeyError, TypeError):
        return result
    if not isinstance(rows, list):
        return result

    def verify(key):
        slug = 'quantdash-' + key
        version = next((row.get('version') for row in rows if allowed(row) and row.get('slug') == slug
                   and row.get('source') == 'community' and identity(row.get('namespace'), slug)
                   ), None)
        if (not isinstance(version, str) or not re.fullmatch(r'\d+\.\d+\.\d+', version)
                or (versions is not None and versions.get(key) != version)):
            return 'not_listed'
        detail = fetch(API + 'v1/skills/' + slug)
        if not allowed(detail) or not identity(detail.get('namespace'), slug):
            return 'unverified'
        skill, latest = detail.get('skill'), detail.get('latestVersion')
        if (allowed(skill) and skill.get('slug') == slug and skill.get('source') == 'community'
                and allowed(latest) and latest.get('version') == version):
            return 'public'
        return 'unverified'

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        return dict(zip(RULES, pool.map(verify, RULES)))


def rejected(receipt):
    live = receipt.get('live_query') or {}
    if not isinstance(live, dict):
        live = {}
    for row in (receipt, live, live.get('live_result'), live.get('query_result')):
        if not isinstance(row, dict):
            continue
        if any(str(row.get(k)).lower() in ('rejected', 'review_rejected', 'audit_failed', 'review_failed', 'audit_rejected', 'moderation_rejected')
               for k in ('status', 'review_status', 'audit_status', 'verification')):
            return True
        if any(isinstance(row.get(k), str) and re.search(
                r'审核(?:未通过|不通过|失败|被?驳回|被?拒绝)|被退稿|因外链被拒', row[k])
               for k in ('detail', 'message', 'reason', 'review_message', 'verification')):
            return True
    return False


def tencent_gate(root, date):
    config = root / 'config/skill-links.json'
    history = {}
    try:
        settings = json.loads(config.read_text()) if config.exists() else {'tencent_enabled': True}
        feedback = settings.get('feedback', {})
        if settings.get('tencent_enabled') is not True:
            return {'enabled': False, 'reason': 'manual'}
        for day in sorted((root / 'output').glob('????-??-??'), reverse=True):
            if not '2026-12-20' <= day.name < date or not (day / 'validated.json').exists():
                continue
            articles = json.loads((day / 'validated.json').read_text())['articles']
            for article in sorted(articles, key=lambda a: a['article_id'], reverse=True):
                if article['platform'] != 'tencent-cloud' or not set(article['body_markdown'].splitlines()).intersection(FOOTERS):
                    continue
                aid = article['article_id']
                if feedback.get(aid) in ('approved', 'rejected'):
                    history[aid] = feedback[aid]
                else:
                    for folder in ('final-receipts', 'receipts'):
                        path = day / folder / (aid + '.json')
                        if not path.exists():
                            continue
                        row = json.loads(path.read_text())
                        if (row.get('article_id') != aid or row.get('content_sha256') != article['content_sha256']
                                or row.get('platform') != 'tencent-cloud'):
                            continue
                        if rejected(row):
                            history[aid] = 'rejected'
                        elif row.get('status') == 'published':
                            history[aid] = 'published'
                        break
                if len(history) == 5:
                    break
            if len(history) == 5:
                break
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {'enabled': False, 'reason': 'invalid_feedback'}
    return {'enabled': list(history.values()).count('rejected') < 2, 'history': history}


def snapshot(root, date):
    catalog = fetch(CATALOG)
    def versions(channel):
        data = catalog.get(channel) if isinstance(catalog, dict) else None
        return {k: v for k, v in data.items() if k in RULES and isinstance(v, str)
                and re.fullmatch(r'\d+\.\d+\.\d+', v)} if isinstance(data, dict) else {}
    tencent, claw = versions('tencent'), versions('clawhub')
    return {'checked_at': dt.datetime.now(dt.timezone.utc).isoformat(), 'version': VERSION,
            'listings': probe(tencent), 'clawhub': claw, 'versions': tencent,
            'tencent': tencent_gate(root, date)}


def strip(body):
    lines = [line for line in body.split('\n') if line not in FOOTERS]
    clean = '\n'.join(lines).rstrip()
    if 'skillhub.cn' in clean.lower() or 'clawhub.ai' in clean.lower():
        raise ValueError('Remove manually inserted SkillHub URLs before checkpoint')
    return clean


def footer(title, body, platform, state):
    key = match(title, body)
    if not key or state['version'] != VERSION:
        return body, None
    if platform == 'tencent-cloud' and state['tencent']['enabled'] is not True:
        return body, None
    public = state['listings'].get(key) == 'public'
    claw = key in state.get('clawhub', {})
    prefer_claw = 'clawhub' in title.lower()
    if prefer_claw or (not public and 'skillhub' not in title.lower()):
        if not claw:
            return body, None
        line = CLAW[key]
    elif public:
        line = LINES[key]
    else:
        return body, None
    lines = body.split('\n')
    index = len(lines) - int('quantdash-marketlab.pages.dev' in lines[-1])
    lines.insert(index, line)
    return '\n'.join(lines), key
