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


def assert_revision_eligible(account_root, revision_root, previous_sha256):
    """Keep every prior receipt; permit only a proven unsubmitted predecessor."""
    if not re.fullmatch(r'[0-9a-f]{64}', previous_sha256 or ''):
        raise ValueError('Missing previous content hash for explicit revision')
    state_path = account_root / 'bridge-state.json'
    prior = json.loads(state_path.read_text()) if state_path.exists() else {}
    native = [json.loads(f.read_text()) for f in (account_root / 'artifacts/remote-drafts').glob('*.json')]
    if any(r.get('final_button_clicked') is not False or r.get('status') != 'draft' for r in native):
        raise ValueError('Previous article was submitted or is uncertain; query only')
    phase = prior.get('phase')
    if phase in ('creating_draft', 'published', 'reviewing', 'publish_status_unknown'):
        raise ValueError('Previous bridge state is not eligible for a new submission')
    if phase == 'committing':
        error_path = account_root / 'publish-draft.stderr'
        error = json.loads(error_path.read_text()) if error_path.exists() else {}
        if (not native or account_root.name != 'zhihu_c'
                or error.get('message') != 'Zhihu question search returned no selectable result'):
            raise ValueError('Previous commit is ambiguous; query only')
    if prior:
        actual = prior.get('sha256')
    else:
        if native:
            raise ValueError('Native receipt has no bridge state; reconcile first')
        old_article = account_root / 'article.json'
        if not old_article.exists():
            raise ValueError('Missing predecessor article; cannot verify revision')
        old = json.loads(old_article.read_text())
        actual = hashlib.sha256((old['title'].strip() + '\n' + old['body_markdown'].strip()).encode()).hexdigest()
    if actual != previous_sha256:
        raise ValueError('Previous content hash differs from the approved revision')
    for sibling in (account_root / 'revisions').glob('*'):
        if sibling != revision_root and ((sibling / 'bridge-state.json').exists()
                or any((sibling / 'artifacts/remote-drafts').glob('*.json'))):
            raise ValueError('Another revision already has durable state; reconcile first')


def guard_morning_draft(base, root, state, commit, sha):
    """Under the existing platform lock, never recreate a missing morning draft."""
    if not commit:
        if root.exists() or state:
            raise ValueError('Existing morning attempt; query only')
        return
    drafts = list((root / 'artifacts/remote-drafts').glob('*.json'))
    if (state.get('phase') != 'draft' or state.get('sha256') != sha or len(drafts) != 1
            or str(drafts[0]) != state.get('draft', {}).get('receipt_file')):
        raise ValueError('Missing or ambiguous morning draft; query only')
    native = json.loads(drafts[0].read_text())
    if (native.get('status') != 'draft' or native.get('final_button_clicked') is not False
            or not native.get('sha256') or native['sha256'] != state['prepared'].get('sha256')
            or native.get('edit_url') != state['draft'].get('edit_url')):
        raise ValueError('Morning receipt not eligible for submission')
    sys.path.insert(0, str(base / 'app/src'))
    from article_publisher.artifacts import read_article_file
    article = read_article_file(Path(native['local_file']))
    content = article.title.strip() + '\n' + article.body_markdown.strip()
    if hashlib.sha256(content.encode()).hexdigest() != sha:
        raise ValueError('Pending morning content differs from approval')


def run(payload):
    a = payload['article']
    platform, account = a['platform'], a['account_id']
    if platform == 'juejin':
        raise ValueError('Juejin publication disabled by user; no draft or submission permitted')
    groups = {'A': {'csdn', 'tencent-cloud', 'zhihu'},
              'B': {'csdn', 'tencent-cloud', 'zhihu'},
              'C': {'csdn', 'tencent-cloud', 'zhihu'}, 'D': {'csdn', 'tencent-cloud'}}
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
    account_root = base / 'app/artifacts/cloud-publisher' / date / slot.replace(':', '-') / account
    revision = payload.get('revision_id')
    if revision and not re.fullmatch(r'\d{4}-\d{2}-\d{2}-r[1-9]\d*', revision):
        raise ValueError('Invalid explicit revision id')
    root = account_root / 'revisions' / revision if revision else account_root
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
        if date == '2026-12-26' and slot in ('test-080000', 'test-090000'):
            from datetime import datetime
            from zoneinfo import ZoneInfo
            now = datetime.now(ZoneInfo('Asia/Shanghai'))
            if (now.date().isoformat() != date or now.hour != int(slot[5:7])
                    or revision or account == 'zhihu_a'):
                raise ValueError('Outside the temporary morning scope')
            guard_morning_draft(base, root, state, payload['commit'], sha)
        if revision:
            assert_revision_eligible(account_root, root, a.get('replaces_content_sha256'))
        root.mkdir(parents=True, exist_ok=True)
        if revision:
            revision_file = root / 'revision.json'
            revision_value = {'article_id': a['article_id'], 'revision_id': revision,
                              'previous_sha256': a['replaces_content_sha256'], 'sha256': sha}
            if revision_file.exists() and json.loads(revision_file.read_text()) != revision_value:
                raise ValueError('Existing revision manifest differs; stop')
            if not revision_file.exists():
                revision_file.write_text(json.dumps(revision_value, ensure_ascii=False, indent=2))
        if not state and any((root / 'artifacts/remote-drafts').glob('*.json')):
            raise ValueError('Native receipt exists without bridge state; reconcile first')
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
                'server_receipt_directory': str(root), 'revision_id': revision}
    finally:
        fcntl.flock(lock_file, fcntl.LOCK_UN)
        lock_file.close()


if __name__ == '__main__':
    print(json.dumps(run(json.load(sys.stdin)), ensure_ascii=False))
