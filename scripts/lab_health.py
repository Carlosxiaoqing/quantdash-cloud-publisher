"""Public URL checks only. No browser execution, analytics events or user credentials."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess

BASE = 'https://quantdash-marketlab.pages.dev'
TEMPLATES = ('api', 'average', 'volume', 'drawdown', 'returns', 'strategy', 'export')
CHANNELS = ('csdn', 'zhihu', 'tencent')


def link(template, channel):
    if template not in TEMPLATES or channel not in CHANNELS:
        raise ValueError('Invalid MarketLab template or channel')
    return f'{BASE}/?template={template}&utm_source={channel}'


def fetch(url):
    response = subprocess.run(
        ['curl', '-q', '-sS', '--max-time', '12', '--max-filesize', '12000000',
         '-w', '\n%{http_code}', url], capture_output=True, timeout=18)
    if response.returncode:
        return 0, ''
    body, _, code = response.stdout.rpartition(b'\n')
    return int(code), body.decode('utf-8', 'replace')


def check(url):
    status, body = fetch(url)
    script = re.search(r'src="(/assets/index-[\w-]+\.js)"', body)
    if status == 200 and 'MarketLab' in body and script:
        return 'ok', script[1]
    if status in (404, 410, 500, 502, 503, 504):
        retry, _ = fetch(url)
        if retry == status:
            return 'offline', ''
    return 'unknown', ''


def probe():
    urls = [link(t, c) for t in TEMPLATES for c in CHANNELS]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = dict(zip(urls, pool.map(check, urls)))
    bundles = {}
    for _, path in results.values():
        if path and path not in bundles:
            status, js = fetch(BASE + path)
            bundles[path] = status == 200 and 'utm_source' in js and 'auth/register' in js
    states = {url: ('unknown' if path and not bundles[path] else state)
              for url, (state, path) in results.items()}
    return {'checked_at': datetime.now(timezone.utc).isoformat(), 'urls': states}


if __name__ == '__main__':
    report = probe()
    path = Path(__file__).resolve().parents[1] / 'evidence/lab-health.json'
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print('Verified MarketLab routes:', list(report['urls'].values()).count('ok'), '/', len(report['urls']))
