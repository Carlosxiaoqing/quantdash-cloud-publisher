import datetime as dt,fcntl,json,sys,os,time,tempfile
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher');sys.path.insert(0,str(base/'app/src'))
from article_publisher.platforms.registry import publisher_for_platform
payload=json.load(sys.stdin);out=[]
reads={'/developer/api/user/notify/unread','/developer/api/common/rb/config','/developer/api/common/check-article-classify-manager','/developer/api/creator/checkUserWhitelist','/developer/api/article/getUserArticleDrafts','/developer/api/common/getAds'}
lock=(base/'data/locks/tencent-cloud.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
try:
 for account in ['tencent_a','tencent_b']:
  os.environ.update(TENCENT_CLOUD_BROWSER_PROFILE=str(base/'browser-profiles'/account),TENCENT_CLOUD_HEADLESS='true',TENCENT_CLOUD_REMOTE_LOGIN='false')
  pub=publisher_for_platform(base/'app/artifacts/cloud-publisher/2026-12-23/15-00'/account,'tencent-cloud');events=[];blocked=[];errors=[]
  with pub._open_page() as page:
   def safe_url(url):
    u=urlsplit(url);return {'host':u.hostname,'path':u.path,'query_keys':list(parse_qs(u.query))}
   def route(r):
    if r.request.method in ['GET','HEAD','OPTIONS'] or urlsplit(r.request.url).path in reads:return r.continue_()
    blocked.append({'method':r.request.method,'path':urlsplit(r.request.url).path});r.abort()
   page.context.route('**/*',route)
   page.on('framenavigated',lambda f: events.append({'url':safe_url(f.url),'main_frame':f==page.main_frame}) if f==page.main_frame else None)
   page.on('pageerror',lambda e:errors.append(str(e)[:300]))
   page.goto(pub.config.editor_url,wait_until='domcontentloaded',timeout=45000)
   started=time.monotonic();error='';status=''
   try:pub._ensure_logged_in(page);pub._prepare_markdown_editor(page);status='passed'
   except Exception as exc:status='failed';error=str(exc)
   observed=page.evaluate('''() => {const vis=n=>!!(n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden');const ns=[...document.querySelectorAll('.cm-content')];return {title_count:document.querySelectorAll('textarea.cdc-article-editor__title-input').length,legacy_title_count:document.querySelectorAll('textarea.article-title').length,cm_nodes:ns.map(n=>({visible:vis(n),language:n.getAttribute('data-language'),editable:n.getAttribute('contenteditable'),has_view:!!n.cmTile?.view,view_matches:n.cmTile?.view?.contentDOM===n,doc_chars:n.cmTile?.view?.state?.doc?.length})),ready_state:document.readyState,legacy_cm_count:document.querySelectorAll('.CodeMirror').length,monaco_models:window.monaco?.editor?.getModels?.().length||0}}''')
   out.append({'account_id':account,'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),'status':status,'error':error,'elapsed_seconds':round(time.monotonic()-started,2),'url':safe_url(page.url),'navigations':events,'observed':observed,'page_errors':errors,'blocked_write_requests':blocked,'platform_writes':0})
 print(json.dumps({'records':out},ensure_ascii=False))
finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
