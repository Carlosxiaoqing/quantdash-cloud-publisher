import json,sys,datetime as dt,hashlib,fcntl
from pathlib import Path
p=json.load(sys.stdin);base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher');lock=(base/'data/locks/tencent-cloud.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
try:
 assert {r['article_id'] for r in p['records']}=={'2026-12-23_1500_A_tencent-cloud','2026-12-23_1500_B_tencent-cloud'}
 for r in p['records']:
  root=base/'app/artifacts/cloud-publisher/2026-12-23/15-00'/r['account_id'];s=json.loads((root/'bridge-state.json').read_text());n=json.loads(Path(s['draft']['receipt_file']).read_text());assert s['sha256']==r['content_sha256'] and n['final_button_clicked'] is True and n['public_url']==r['public_url']
 marker=base/'app/artifacts/cloud-publisher/2026-12-23/recovery-authorizations/tencent-ab-20261223.json';v=json.loads(marker.read_text());v.update(status='consumed_completed',completed_at=dt.datetime.now(dt.timezone.utc).isoformat(),records=p['records']);marker.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
 module=base/'app/src/article_publisher/platforms/tencent_cloud_new_editor.py'
 print(json.dumps({'status':'consumed_completed','marker':str(marker),'adapter_sha256':hashlib.sha256(module.read_bytes()).hexdigest(),'records':p['records']},ensure_ascii=False))
finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
