import datetime as dt,fcntl,json,sys,os,types,hashlib,tempfile
from pathlib import Path
from urllib.parse import urlsplit
base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher');sys.path.insert(0,str(base/'app/src'))
from article_publisher.platforms.registry import publisher_for_platform
from article_publisher.artifacts import read_article_file
from article_publisher.platforms.base import without_missing_labels
payload=json.load(sys.stdin);import importlib;mod=importlib.import_module('article_publisher.platforms.tencent_cloud_new_editor');assert hashlib.sha256(Path(mod.__file__).read_bytes()).hexdigest()==hashlib.sha256(payload['source'].encode()).hexdigest()
reads={'/developer/api/user/notify/unread','/developer/api/common/rb/config','/developer/api/common/check-article-classify-manager','/developer/api/creator/checkUserWhitelist','/developer/api/article/getUserArticleDrafts','/developer/api/common/getAds','/developer/api/tag/search','/developer/api/column/getColumnsByUser'}
lock=(base/'data/locks/tencent-cloud.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);records=[]
try:
 for round_no in [1]:
  for account in ['tencent_a','tencent_b']:
   os.environ.update(TENCENT_CLOUD_BROWSER_PROFILE=str(base/'browser-profiles'/account),TENCENT_CLOUD_HEADLESS='true',TENCENT_CLOUD_REMOTE_LOGIN='false')
   root=base/'app/artifacts/cloud-publisher/2026-12-23/15-00'/account;old=publisher_for_platform(root,'tencent-cloud');state=json.loads((root/'bridge-state.json').read_text());article=read_article_file(Path(state['prepared']['local_file']));blocked=[]
   with tempfile.TemporaryDirectory(prefix='quantdash-candidate-') as scratch:
    pub=mod.TencentCloudNewEditorPublisher(config=old.config,profile_dir=old.profile_dir,artifacts_dir=Path(scratch),headless=True,remote_login_enabled=False)
    with pub._open_page() as page:
     def route(r):
      if r.request.method in ['GET','HEAD','OPTIONS'] or urlsplit(r.request.url).path in reads:return r.continue_()
      blocked.append({'method':r.request.method,'path':urlsplit(r.request.url).path});r.abort()
     page.context.route('**/*',route);started=__import__('time').monotonic();r={'account_id':account,'round':round_no}
     try:
      page.goto(pub.config.editor_url,wait_until='domcontentloaded',timeout=45000);pub._ensure_logged_in(page);pub._prepare_markdown_editor(page)
      pub._wait_visible(page,'title').fill(article.title);pub._set_editor_body(page,article.body_markdown);pub._verify_existing_editor_content(page,article)
      pub._open_publish_dialog(page);missing=pub._fill_publish_settings(page,article);effective=without_missing_labels(article,tags=missing['missing_tags']);settings=pub._assert_publish_settings(page,effective);final=pub._wait_visible(page,'final_publish')
      assert not final.is_disabled();assert pub._new_body(page)==article.body_markdown
      r.update(status='passed',full_body_roundtrip_exact=True,content_sha256=hashlib.sha256((article.title.strip()+'\n'+article.body_markdown.strip()).encode()).hexdigest(),settings_verified=True,missing_tags=missing['missing_tags'],final_button_enabled=True)
     except Exception as exc:r.update(status='failed',error=type(exc).__name__+': '+str(exc))
     r.update(elapsed_seconds=round(__import__('time').monotonic()-started,2),checked_at=dt.datetime.now(dt.timezone.utc).isoformat(),blocked_write_requests=blocked,final_button_clicked=False,platform_drafts_created=0,platform_submissions=0);records.append(r)
 print(json.dumps({'records':records,'candidate_sha256':hashlib.sha256(payload['source'].encode()).hexdigest(),'writes_blocked':True},ensure_ascii=False))
finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
