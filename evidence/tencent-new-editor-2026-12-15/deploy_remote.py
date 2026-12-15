import ast,datetime as dt,fcntl,hashlib,json,os,stat,sys
from pathlib import Path
p=json.load(sys.stdin);base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher')
module=base/'app/src/article_publisher/platforms/tencent_cloud_browser.py'
native=module.with_name('tencent_cloud_new_editor.py')
config=base/'app/platforms/tencent-cloud/browser.json'
lock=(base/'data/locks/tencent-cloud.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
sha=lambda b:hashlib.sha256(b).hexdigest()
try:
 original=module.read_bytes();old_config=config.read_bytes();old_native=native.read_bytes() if native.exists() else None
 assert sha(original)==p['expected_module_sha256'],'Unexpected deployed adapter; stop'
 assert json.loads(old_config)==p['original_config'],'Global editor config changed; stop'
 assert old_native is None,'Native adapter already exists; inspect instead of overwrite'
 ns={};exec(compile(p['patch_source'],'<reviewed-native-factory-patch>','exec'),ns)
 changed=ns['patch_source'](original.decode()).encode();new_config=(json.dumps(ns['new_editor_config'](json.loads(old_config)),ensure_ascii=False,indent=2)+'\n').encode();new_native=p['native_source'].encode()
 assert sha(changed)==p['expected_factory_sha256']
 for name,body in [(str(module),changed),(str(native),new_native)]:compile(body.decode(),name,'exec')
 def unchanged_functions(source):return {(n.name,n.lineno):ast.dump(n,include_attributes=False) for n in ast.parse(source).body if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name!='publisher_from_environment'}
 assert unchanged_functions(original)==unchanged_functions(changed),'Legacy methods changed'
 old_jobs={str(f):sha(f.read_bytes()) for f in (base/'app/artifacts/cloud-publisher').glob('**/platforms/tencent-cloud/browser.json')}
 old_receipts={str(f):sha(f.read_bytes()) for f in (base/'app/artifacts/cloud-publisher').glob('**/artifacts/remote-drafts/*.json')}
 stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ');backup=base/'data/adapter-backups'/('native-editor-'+stamp);backup.mkdir(parents=True)
 (backup/'tencent_cloud_browser.py').write_bytes(original);(backup/'browser.json').write_bytes(old_config)
 files=[(native,new_native),(module,changed),(config,new_config)]
 try:
  for target,body in files:
   temp=target.with_name(target.name+'.native-editor.tmp');temp.write_bytes(body);temp.chmod(stat.S_IMODE(target.stat().st_mode) if target.exists() else 0o644);os.replace(temp,target)
  sys.path.insert(0,str(base/'app/src'))
  from article_publisher.platforms.tencent_cloud_browser import publisher_from_environment
  future=publisher_from_environment(base/'app')
  old=publisher_from_environment(base/'app/artifacts/cloud-publisher/2026-12-15/15-00/tencent_b')
  assert type(future).__name__=='TencentCloudNewEditorPublisher' and type(old).__name__=='TencentCloudBrowserPublisher'
  assert all(sha(Path(f).read_bytes())==h for f,h in old_jobs.items())
  assert all(sha(Path(f).read_bytes())==h for f,h in old_receipts.items())
 except BaseException:
  module.write_bytes(original);config.write_bytes(old_config)
  if old_native is None:native.unlink(missing_ok=True)
  else:native.write_bytes(old_native)
  raise
 result={'status':'deployed','deployed_at':dt.datetime.now(dt.timezone.utc).isoformat(),'backup_directory':str(backup),'legacy_before_sha256':sha(original),'legacy_after_sha256':sha(module.read_bytes()),'native_adapter_sha256':sha(native.read_bytes()),'config_before_sha256':sha(old_config),'config_after_sha256':sha(config.read_bytes()),'future_publisher_class':type(future).__name__,'existing_job_publisher_class':type(old).__name__,'existing_job_configs_unchanged':len(old_jobs),'native_receipts_unchanged':len(old_receipts),'legacy_methods_unchanged':True,'platform_drafts_created':0,'platform_submissions':0,'new_editor_url':future.config.editor_url}
 (backup/'deployment.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False))
finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
