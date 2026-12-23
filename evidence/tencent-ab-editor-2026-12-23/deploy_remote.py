import datetime as dt,fcntl,json,sys,hashlib,importlib
from pathlib import Path
p=json.load(sys.stdin);base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher');module=base/'app/src/article_publisher/platforms/tencent_cloud_new_editor.py';sha=lambda f:hashlib.sha256(f.read_bytes()).hexdigest();lock=(base/'data/locks/tencent-cloud.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
try:
 assert sha(module)==p['expected_old_sha256'],'Unexpected deployed version; stop'
 original=module.read_bytes();compile(p['source'],str(module),'exec')
 configs={str(f):sha(f) for f in (base/'app/artifacts/cloud-publisher').glob('**/platforms/tencent-cloud/browser.json')}
 receipts={str(f):sha(f) for f in (base/'app/artifacts/cloud-publisher').glob('**/artifacts/remote-drafts/*.json')}
 parent=base/'app/src/article_publisher/platforms/tencent_cloud_browser.py';parent_hash=sha(parent)
 backup=base/'data/adapter-backups/tencent-ab-20261223';assert not backup.exists(),'Deployment already recorded; inspect before retry';backup.mkdir(parents=True)
 (backup/module.name).write_bytes(original)
 try:
  temp=module.with_suffix('.repair.tmp');temp.write_text(p['source']);temp.replace(module)
  sys.path.insert(0,str(base/'app/src'));mod=importlib.import_module('article_publisher.platforms.tencent_cloud_new_editor');from article_publisher.platforms.tencent_cloud_browser import TencentCloudBrowserPublisher
  assert mod.TencentCloudNewEditorPublisher.publish_draft is TencentCloudBrowserPublisher.publish_draft
  assert mod.TencentCloudNewEditorPublisher.create_draft is TencentCloudBrowserPublisher.create_draft
  assert sha(parent)==parent_hash
  assert all(sha(Path(f))==h for f,h in {**configs,**receipts}.items())
 except BaseException:
  module.write_bytes(original);raise
 r={'status':'deployed','deployed_at':dt.datetime.now(dt.timezone.utc).isoformat(),'before_sha256':hashlib.sha256(original).hexdigest(),'after_sha256':sha(module),'backup_directory':str(backup),'parent_sha256_unchanged':parent_hash,'protected_job_configs':len(configs),'protected_native_receipts':len(receipts),'all_protected_hashes_unchanged':True,'create_and_publish_methods_inherited':True,'platform_drafts_created':0,'platform_submissions':0}
 (backup/'deployment.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps(r))
finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
