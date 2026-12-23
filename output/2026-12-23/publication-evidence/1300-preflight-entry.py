from common import *
import hashlib
run_path=DAY/'publication-evidence/1300-run.json'
run=p.read_json(run_path)
assert run['status']=='preflight_pending', 'Preflight already started; inspect persistent state, do not repeat'
for filename,h in run['baseline_sha256'].items():assert hashlib.sha256(Path(filename).read_bytes()).hexdigest()==h
fresh=set(run['preflight_fresh_article_ids']);query_only=set(run['query_only_article_ids'])
run.update(status='preflighting',preflight_started_at=dt.datetime.now(dt.timezone.utc).isoformat(),preflight_started_article_ids=[])
p.write_json(run_path,run)
receipts=[]
for a in PLANNED:
 aid=a['article_id']
 if PAUSES.get(a['account_id'],{}).get('publication_blocked') is True:
  receipt={'article_id':aid,'status':'account_paused','detail':PAUSES[a['account_id']]['reason'],'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),'platform_action':False}
  p.write_json(DAY/'receipts'/(aid+'.json'),receipt)
  p.write_json(DAY/'receipt-history/preflight-1300'/(aid+'.json'),receipt)
  receipts.append(receipt)
  p.write_json(DAY/'publication-evidence/1300-preflight-result.json',{'date':'2026-12-23','slot':'13:00','commit':False,'receipts':receipts})
  print('policy_skip_no_platform_call',aid,flush=True)
  continue
 if aid in query_only:continue
 if aid not in fresh:continue
 assert a['account_id']!='zhihu_a'
 run['preflight_started_article_ids'].append(aid);p.write_json(run_path,run)
 print('preflight_start',aid,flush=True)
 result=p.publish(ROOT,'2026-12-23','13:00',article_ids=[aid])
 assert len(result['receipts'])==1
 receipt=result['receipts'][0];receipts.append(receipt)
 p.write_json(DAY/'receipt-history/preflight-1300'/(aid+'.json'),receipt)
 p.write_json(DAY/'publication-evidence/1300-preflight-result.json',{'date':'2026-12-23','slot':'13:00','commit':False,'receipts':receipts})
 run['preflight_statuses']={r['article_id']:r.get('status') for r in receipts};p.write_json(run_path,run)
 print('preflight_result',aid,receipt.get('status'),flush=True)
run.update(status='preflight_completed',preflight_completed_at=dt.datetime.now(dt.timezone.utc).isoformat())
p.write_json(run_path,run)
