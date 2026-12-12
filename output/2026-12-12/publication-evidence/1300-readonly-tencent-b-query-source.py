import datetime as dt,fcntl,json,os,sys
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher');root=base/'app/artifacts/cloud-publisher/2026-12-12/13-00/tencent_b'
sys.path.insert(0,str(base/'app/src'))
os.environ.update(TENCENT_CLOUD_BROWSER_PROFILE=str(base/'browser-profiles/tencent_b'),TENCENT_CLOUD_HEADLESS='true',TENCENT_CLOUD_REMOTE_LOGIN='false')
from article_publisher.platforms.registry import publisher_for_platform
publisher=publisher_for_platform(root,'tencent-cloud');state=json.loads((root/'bridge-state.json').read_text());article=json.loads((root/'article.json').read_text())
target=str(state['draft']['remote_id']);responses=[];blocked=[]
lock=(base/'data/locks/tencent-cloud.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
try:
 with sync_playwright() as pw:
  context=pw.chromium.launch_persistent_context(user_data_dir=str(base/'browser-profiles/tencent_b'),headless=True,locale='zh-CN',timezone_id='Asia/Shanghai',service_workers='block',args=['--no-sandbox'])
  def route(r):
   if r.request.method in ['GET','HEAD','OPTIONS']:return r.continue_()
   try:body=r.request.post_data_json
   except Exception:body={}
   if r.request.method=='POST' and urlsplit(r.request.url).path=='/developer/services/ajax/column/article' and isinstance(body,dict) and body.get('action')=='FetchArticleDrafts':return r.continue_()
   blocked.append({'method':r.request.method,'path':urlsplit(r.request.url).path});r.abort()
  context.route('**/*',route)
  page=context.new_page()
  def remember(resp):
   if urlsplit(resp.url).path!='/developer/services/ajax/column/article':return
   try:
    if resp.request.post_data_json.get('action')=='FetchArticleDrafts':responses.append({'http_status':resp.status,'payload':resp.json()})
   except Exception:pass
  page.on('response',remember)
  page.goto(publisher.config.editor_url,wait_until='domcontentloaded',timeout=45000)
  deadline=__import__('time').monotonic()+12
  while not responses and __import__('time').monotonic()<deadline:page.wait_for_timeout(200)
  matched=[];summaries=[]
  for r in responses:
   value=r['payload'];data=value.get('data',{});summaries.append({'http_status':r['http_status'],'code':value.get('code'),'total':data.get('total'),'returned':len(data.get('list',[]))})
   if r['http_status']!=200 or value.get('code')!=0:continue
   for item in data.get('list',[]):
    if str(item.get('id'))==target:
     matched.append({k:item.get(k) for k in ['id','articleId','title','writeTime','updateTime']})
  exact=[m for m in matched if m.get('title')==article['title'] and str(m.get('articleId'))=='0']
  result={'article_id':'2026-12-12_1300_B_tencent-cloud','account_id':'tencent_b','checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),'read_only':True,'allowed_post_actions':['FetchArticleDrafts'],'writes_blocked':True,'response_summaries':summaries,'exact_draft_id':target,'matching_records':matched,'exact_id_title_unpublished_draft_confirmed':bool(exact),'status':'draft' if exact else 'unknown','verification':'live_draft_list_exact_id_and_title' if exact else 'draft_list_not_confirmed','blocked_write_requests':blocked}
  context.close()
 print(json.dumps(result,ensure_ascii=False))
finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
