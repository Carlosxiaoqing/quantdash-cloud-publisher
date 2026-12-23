import datetime as dt,fcntl,hashlib,json,shutil,sys
from pathlib import Path
p=json.load(sys.stdin);base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher');auth=p['authorization'];proofs={x['account_id']:x for x in p['proofs']['records']};expected={'2026-12-23_1500_A_tencent-cloud','2026-12-23_1500_B_tencent-cloud'}
assert set(auth['article_ids'])=={x['article_id'] for x in p['articles']}==expected
assert auth['publication_authorized'] is True and auth['scope']=='user_requested_two_article_recovery'
lock=(base/'data/locks/tencent-cloud.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
try:
 assert hashlib.sha256((base/'app/src/article_publisher/platforms/tencent_cloud_new_editor.py').read_bytes()).hexdigest()==auth['deployed_adapter_sha256']
 marker=base/'app/artifacts/cloud-publisher/2026-12-23/recovery-authorizations/tencent-ab-20261223.json';assert not marker.exists(),'Authorization already used; query only'
 roots=[]
 for a in p['articles']:
  proof=proofs[a['account_id']];assert proof['creator_inventory_complete'] and not proof['exact_or_normalized_title_matches']
  assert (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(proof['checked_at'])).total_seconds()<600
  assert len(proof['draft_observations'])==2
  for d in proof['draft_observations']:assert d['http_status']==200 and d['total']==len(d['rows'])
  ids=lambda d:{str(x.get('draftId') or x.get('id') or x.get('articleId')) for x in d['rows']}
  assert ids(proof['draft_observations'][0])==ids(proof['draft_observations'][1])
  root=base/'app/artifacts/cloud-publisher/2026-12-23/15-00'/a['account_id'];s=json.loads((root/'bridge-state.json').read_text())
  assert s['phase']=='creating_draft' and not s.get('draft') and not list((root/'artifacts/remote-drafts').glob('*.json'))
  assert s['sha256']==a['content_sha256']==auth['approved_content_hashes'][a['article_id']]
  assert hashlib.sha256((a['title'].strip()+'\n'+a['body_markdown'].strip()).encode()).hexdigest()==a['content_sha256']
  old=json.loads((root/'article.json').read_text());assert all(old[k]==a[k] for k in ['title','summary','body_markdown'])
  error=json.loads((root/'create-draft.stderr').read_text())['message'];assert error in ['Expected the blank Tencent compose page; refusing editor migration','Tencent native Markdown editor did not become uniquely ready']
  roots.append((a,root,s))
 marker.parent.mkdir(parents=True,exist_ok=True);marker.write_text(json.dumps({'authorization':auth,'proofs':p['proofs'],'restore_started_at':dt.datetime.now(dt.timezone.utc).isoformat()},ensure_ascii=False,indent=2))
 records=[]
 for a,root,s in roots:
  backup=base/'app/artifacts/cloud-publisher/2026-12-23/recovery-backups/tencent-ab-20261223'/a['account_id'];shutil.copytree(root,backup)
  s.update(phase='prepared',recovery_id='tencent-ab-20261223',recovery_authorized_at=dt.datetime.now(dt.timezone.utc).isoformat());temp=root/'bridge-state.recovery.tmp';temp.write_text(json.dumps(s,ensure_ascii=False,indent=2));temp.replace(root/'bridge-state.json')
  records.append({'article_id':a['article_id'],'previous_phase':'creating_draft','phase':'prepared','backup':str(backup),'sha256':s['sha256']})
 print(json.dumps({'status':'restored_once','records':records,'platform_actions':0},ensure_ascii=False))
finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
