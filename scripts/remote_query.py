"""Read persisted receipts and perform live adapter checks; never create or submit."""
import datetime as dt
import fcntl
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def run(payload):
    base = Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher')
    date, slot = payload['date'], payload['slot']
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) or not (
            slot in ('13:00', '15:00') or re.fullmatch(r'test-\d{6}',slot)):
        raise ValueError('Invalid receipt query identity')
    sys.path.insert(0,str(base/'app/src'))
    from article_publisher.artifacts import read_article_file
    from article_publisher.platforms.registry import publisher_for_platform
    records = []
    for article in payload['articles']:
        platform, account = article['platform'], article['account_id']
        group = article['group']
        if (platform not in ('csdn','tencent-cloud','zhihu') or group not in ('A','B','C','D')
                or (group == 'D' and platform == 'zhihu')
                or account != ('tencent' if platform == 'tencent-cloud' else platform)+'_'+group.lower()
                or article['article_id'] != f'{date}_{slot.replace(":", "")}_{group}_{platform}'):
            raise ValueError('Query account is outside the active matrix')
        root = base/'app/artifacts/cloud-publisher'/date/slot.replace(':','-')/account
        state_file = root/'bridge-state.json'
        state = json.loads(state_file.read_text()) if state_file.exists() else {}
        draft = state.get('draft',{})
        record = {'article_id':article['article_id'], 'account_id':account,'platform':platform,
                  'phase':state.get('phase','not_started'),'status':'unknown',
                  'checked_at':dt.datetime.now(dt.timezone.utc).isoformat()}
        native_path = Path(draft.get('receipt_file','/nonexistent'))
        if not native_path.is_file():
            record['detail']='No verified native draft receipt; inspect existing diagnostics, do not recreate'
            if state.get('phase') in ('prepared','creating_draft'):
                record['submission_status']='not_submitted'
            records.append(record)
            continue
        native = json.loads(native_path.read_text())
        record.update(remote_id=native.get('remote_id'),edit_url=native.get('edit_url'),
                      final_button_clicked=native.get('final_button_clicked'),
                      stored_status=native.get('status'),public_url=native.get('public_url'))
        lock = (base/'data/locks'/(platform+'.lock')).open('a+')
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            prefix = platform.upper().replace('-','_')
            os.environ.update(PYTHONPATH=str(base/'app/src'))
            os.environ[prefix+'_BROWSER_PROFILE']=str(base/'browser-profiles'/account)
            os.environ[prefix+'_HEADLESS']='true'
            os.environ[prefix+'_REMOTE_LOGIN']='false'
            proc = subprocess.run([sys.executable,'-m','article_publisher','--root',str(root),
                                   'publish-status','--platform',platform,'--url',draft['edit_url']],
                                  capture_output=True,text=True,timeout=150)
            record['cli_exit_code']=proc.returncode
            if proc.returncode:
                record['detail']=proc.stderr[-1800:]
            else:
                result=json.loads(proc.stdout)
                record['query_result']=result
                record['status']=result.get('status','unknown')
                if result.get('public_url'):record['public_url']=result['public_url']
                if result.get('verification') == 'stored_receipt':
                    approved=read_article_file(Path(native['local_file']))
                    live=None
                    if native.get('public_url') and platform in ('csdn','zhihu'):
                        module=importlib.import_module('article_publisher.platforms.'+platform+'_browser')
                        public=module._probe_publication_http(native['public_url'],native['remote_id'],approved.title,timeout=10)
                        if public:
                            live={'status':'published','public_url':public,'verification':'live_public_page'}
                    if live is None:
                        result_live=publisher_for_platform(root,platform).check_publication(approved,native['remote_id'])
                        live=({'status':result_live.status,'public_url':result_live.public_url,
                               'remote_id':result_live.remote_id,'verification':'live_adapter_check'}
                              if result_live else {'status':'unknown','verification':'live_not_confirmed'})
                    record['live_result']=live
                    record['status']=live['status']
                    if live.get('public_url'):record['public_url']=live['public_url']
        except Exception as exc:
            record['status']='unknown'
            record['detail']=type(exc).__name__+': '+str(exc)
        finally:
            fcntl.flock(lock,fcntl.LOCK_UN)
            lock.close()
        records.append(record)
        (root/'cloud-receipt-query.json').write_text(json.dumps(record,ensure_ascii=False,indent=2))
    return {'date':date,'slot':slot,'records':records}


if __name__ == '__main__':
    print(json.dumps(run(json.load(sys.stdin)),ensure_ascii=False))
