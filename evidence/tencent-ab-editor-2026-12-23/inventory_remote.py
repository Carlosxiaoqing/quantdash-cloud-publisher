import datetime as dt,fcntl,json,sys,time,re,hashlib
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher');sys.path.insert(0,str(base/'app/src'))
from article_publisher.platforms.registry import publisher_for_platform
payload=json.load(sys.stdin);results=[]
reads={'/developer/api/creator/articleList','/developer/api/creator/articleListNum','/developer/api/article/getUserArticleDrafts','/developer/api/user/notify/unread','/developer/api/common/rb/config','/developer/api/common/check-article-classify-manager','/developer/api/creator/checkUserWhitelist','/developer/api/common/getAds'}
def listing(v):
 if isinstance(v,dict) and isinstance(v.get('data'),dict):return v['data']
 return v
def draft_rows(v):
 rows=[]
 def walk(x):
  if isinstance(x,dict):
   if x.get('title') and any(k in x for k in ['id','draftId','articleId']):rows.append({k:x.get(k) for k in ['id','draftId','articleId','title','status','hostStatus'] if k in x})
   else:
    for y in x.values():walk(y)
  elif isinstance(x,list):
   for y in x:walk(y)
 walk(v);return rows
lock=(base/'data/locks/tencent-cloud.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
try:
 with sync_playwright() as pw:
  for a in payload['articles']:
   account=a['account_id'];assert account in ['tencent_a','tencent_b']
   root=base/'app/artifacts/cloud-publisher/2026-12-23/15-00'/account;pub=publisher_for_platform(root,'tencent-cloud');blocked=[];creator=[]
   c=pw.chromium.launch_persistent_context(user_data_dir=str(base/'browser-profiles'/account),headless=True,locale='zh-CN',timezone_id='Asia/Shanghai',service_workers='block',args=['--no-sandbox'])
   def route(r):
    req=r.request;path=urlsplit(req.url).path
    try:action=req.post_data_json.get('action')
    except Exception:action=None
    if req.method in ['GET','HEAD','OPTIONS'] or (req.method=='POST' and (path in reads or (path=='/developer/services/ajax/column/article' and action=='FetchArticleDrafts'))):return r.continue_()
    blocked.append({'method':req.method,'path':path});r.abort()
   c.route('**/*',route);page=c.new_page()
   def remember(resp):
    if urlsplit(resp.url).path=='/developer/api/creator/articleList':
     try:creator.append({'status':resp.status,'body':resp.json()})
     except Exception:pass
   page.on('response',remember)
   page.goto(pub.config.creator_article_list_url,wait_until='domcontentloaded',timeout=45000)
   limit=time.monotonic()+20
   while not creator and time.monotonic()<limit:page.wait_for_timeout(250)
   assert creator and creator[-1]['status']==200,'Creator inventory response missing'
   first=listing(creator[-1]['body']);total=first['total'];items=list(first['list']);size=len(items);assert size or not total
   for n in range(2,(total+size-1)//size+1) if total else []:
    resp=c.request.post('https://cloud.tencent.com/developer/api/creator/articleList',data={'hostStatus':0,'sortType':'create','page':n,'pageSize':size});assert resp.status==200
    value=listing(resp.json());assert value['total']==total;items.extend(value['list'])
   assert len(items)==len({str(x['articleId']) for x in items})==total
   draft_obs=[]
   for path,data in [('/developer/services/ajax/column/article',{'action':'FetchArticleDrafts'}),('/developer/api/article/getUserArticleDrafts',{'page':1,'pageSize':100})]:
    resp=c.request.post('https://cloud.tencent.com'+path,data=data);value=resp.json();v=listing(value);rows=draft_rows(value)
    draft_obs.append({'path':path,'http_status':resp.status,'top_level_keys':list(value),'data_keys':list(v) if isinstance(v,dict) else [],'total':v.get('total') if isinstance(v,dict) else None,'rows':rows,'code':value.get('code')})
   norm=lambda s:re.sub(r'\s+','',s).casefold()
   matches=[{'kind':'article',**{k:x.get(k) for k in ['articleId','title','status','hostStatus']}} for x in items if norm(x.get('title',''))==norm(a['title'])]
   matches += [{'kind':'draft',**x} for obs in draft_obs for x in obs['rows'] if norm(x['title'])==norm(a['title'])]
   state=json.loads((root/'bridge-state.json').read_text())
   results.append({'article_id':a['article_id'],'account_id':account,'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),'read_only':True,'creator_inventory_complete':True,'creator_total':total,'creator_records':[{k:x.get(k) for k in ['articleId','title','status','hostStatus','rejectInfo','createTime']} for x in items],'draft_observations':draft_obs,'exact_or_normalized_title_matches':matches,'bridge_phase':state['phase'],'has_native_receipt':bool(list((root/'artifacts/remote-drafts').glob('*.json'))),'blocked_write_requests':blocked})
   c.close()
 print(json.dumps({'records':results,'platform_drafts_created':0,'platform_submissions':0},ensure_ascii=False))
finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
