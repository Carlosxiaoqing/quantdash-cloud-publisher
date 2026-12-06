"""Runs over SSH using existing platform CLIs; preserves remote receipts for retries."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def run(payload):
    a = payload['article']
    platform, account = a['platform'], a['account_id']
    groups = {'A': {'csdn', 'tencent-cloud', 'zhihu', 'juejin'},
              'B': {'csdn', 'tencent-cloud', 'zhihu', 'juejin'},
              'C': {'csdn', 'tencent-cloud', 'zhihu'}, 'D': {'csdn', 'tencent-cloud', 'juejin'}}
    group = a['group']
    if group not in groups or platform not in groups[group]:
        raise ValueError('Account excluded from the confirmed group matrix')
    expected = ('tencent' if platform == 'tencent-cloud' else platform) + '_' + group.lower()
    if account != expected:
        raise ValueError('Account/platform mismatch')
    date, slot = payload['date'], payload['slot']
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) or not (slot in ('13:00', '15:00') or re.fullmatch(r'test-\d{6}', slot)):
        raise ValueError('Invalid date or slot')
    if a['article_id'] != f'{date}_{slot.replace(":", "")}_{group}_{platform}':
        raise ValueError('Article identity mismatch')
    base = Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher')
    if Path(payload['remote_root']) != base:
        raise ValueError('Unexpected publisher root')
    profile = base / 'browser-profiles' / account
    if not profile.is_dir():
        raise ValueError('Existing account profile is missing; will not create or log in')
    root = base / 'app/artifacts/cloud-publisher' / date / slot.replace(':', '-') / account
    root.mkdir(parents=True, exist_ok=True)
    lock_file = (base / 'data/locks' / (platform + '.lock')).open('a+')
    fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    env = dict(os.environ)
    prefix = platform.upper().replace('-', '_')
    env.update(PYTHONPATH=str(base / 'app/src'))
    env[prefix + '_BROWSER_PROFILE'] = str(profile)
    env[prefix + '_HEADLESS'] = 'true'
    env[prefix + '_REMOTE_LOGIN'] = 'false'
    env[prefix + '_LOGIN_TIMEOUT_SECONDS'] = '30'
    state_file = root / 'bridge-state.json'
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    sha = hashlib.sha256((a['title'].strip() + '\n' + a['body_markdown'].strip()).encode()).hexdigest()
    if sha != a['content_sha256']:
        raise ValueError('Article content hash mismatch')
    if state and state['sha256'] != sha:
        raise ValueError('Existing remote slot has different content; explicit revision needed')

    def store():
        temp = state_file.with_suffix('.tmp')
        temp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
        temp.replace(state_file)

    def cli(command, *args):
        proc = subprocess.run([sys.executable, '-m', 'article_publisher', '--root', str(root), command, *args],
                              capture_output=True, text=True, env=env, timeout=150)
        (root / (command + '.stdout')).write_text(proc.stdout)
        (root / (command + '.stderr')).write_text(proc.stderr)
        if proc.returncode:
            raise RuntimeError(f'{command} failed; inspect {root}/{command}.stderr')
        return json.loads(proc.stdout)

    try:
        if not state:
            shutil.copytree(base / 'app/platforms' / platform, root / 'platforms' / platform, dirs_exist_ok=True)
            (root / 'article.json').write_text(json.dumps({k: a[k] for k in ('title', 'summary', 'body_markdown')}, ensure_ascii=False))
            prepared = cli('prepare-draft', '--platform', platform, '--input', str(root / 'article.json'))
            state.update(sha256=sha, prepared=prepared, phase='prepared')
            store()
        if state['phase'] in ('creating_draft', 'committing'):
            if state.get('draft'):
                result = cli('publish-status', '--platform', platform, '--url', state['draft']['edit_url'])
                return {'article_id': a['article_id'], 'status': result.get('status', 'unknown'), 'result': result}
            raise RuntimeError('Prior draft creation ambiguous; inspect server receipts, do not create another')
        if not state.get('draft'):
            state['phase'] = 'creating_draft'
            store()
            p = state['prepared']
            state['draft'] = cli('create-draft', '--platform', platform, '--file', p['local_file'], '--expected-sha256', p['sha256'])
            state['phase'] = 'draft'
            store()
        url = state['draft']['edit_url']
        if state['phase'] in ('published', 'reviewing', 'publish_status_unknown'):
            result = cli('publish-status', '--platform', platform, '--url', url)
        elif payload['commit']:
            cli('publish-preflight', '--platform', platform, '--url', url)
            state['phase'] = 'committing'
            store()
            # Native publish-draft persists its own before-click flag and only polls on ambiguous retries.
            result = cli('publish-draft', '--platform', platform, '--url', url)
            state['phase'] = result.get('status', 'publish_status_unknown')
            store()
        else:
            result = cli('publish-preflight', '--platform', platform, '--url', url)
        return {'article_id': a['article_id'], 'status': result.get('status', 'unknown'), 'result': result,
                'server_receipt_directory': str(root)}
    finally:
        fcntl.flock(lock_file, fcntl.LOCK_UN)
        lock_file.close()


if __name__ == '__main__':
    print(json.dumps(run(json.load(sys.stdin)), ensure_ascii=False))
