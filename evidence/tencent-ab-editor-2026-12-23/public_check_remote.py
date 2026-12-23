import json,sys,urllib.request,urllib.error,re,hashlib,datetime as dt,fcntl,os
from pathlib import Path
from urllib.parse import urlsplit
from html import unescape
p=json.load(sys.stdin);rows=[]
for a in p['articles']:
 r={'article_id':a['article_id'],'url':a['public_url'],'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),'anonymous_no_cookies':True}
 try:
  with urllib.request.urlopen(urllib.request.Request(a['public_url'],headers={'User-Agent':'Mozilla/5.0'}),timeout=20) as response:
   r['http_status']=response.status;body=response.read().decode('utf-8','replace')
  norm=lambda s:re.sub(r'\s+','',unescape(re.sub('<[^>]+>','',s)))
  r.update(title_matches_h1=any(norm(a['title'])==norm(s) for s in re.findall('<h1[^>]*>(.*?)</h1>',body,re.S|re.I)),page_sha256=hashlib.sha256(body.encode()).hexdigest(),review_notice_present=any(x in body for x in ['该文章正在审核','文章审核中','该文章审核未通过','内容正在审核']))
 except urllib.error.HTTPError as error:r.update(http_status=error.code,error='HTTP '+str(error.code)+'; body not processed')
 except Exception as error:r['error']=type(error).__name__+': '+str(error)
 rows.append(r)
base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher');sys.path.insert(0,str(base/'app/src'));from article_publisher.platforms.registry import publisher_for_platform
lock=(base/'data/locks/tencent-cloud.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
try:
 os.environ.update(TENCENT_CLOUD_BROWSER_PROFILE=str(base/'browser-profiles/tencent_b'),TENCENT_CLOUD_HEADLESS='true',TENCENT_CLOUD_REMOTE_LOGIN='false');pub=publisher_for_platform(base/'app/artifacts/cloud-publisher/2026-12-23/15-00/tencent_b','tencent-cloud')
 with pub._open_page() as page:
  def route(r):
   path=urlsplit(r.request.url).path
   if r.request.method in ['GET','HEAD','OPTIONS'] or path in ['/developer/api/creator/articleList','/developer/api/creator/articleListNum','/developer/api/user/notify/unread','/developer/api/common/rb/config','/developer/api/common/getAds']:return r.continue_()
   r.abort()
  page.context.route('**/*',route);page.goto(pub.config.creator_article_list_url,wait_until='domcontentloaded',timeout=45000);target=next(x for x in p['articles'] if x['account_id']=='tencent_b');node=page.get_by_text(target['title'],exact=True).first;node.wait_for(timeout=15000)
  visible=node.evaluate('(n)=>n.parentElement.parentElement.innerText');r=page.context.request.post('https://cloud.tencent.com/developer/api/creator/articleList',data={'hostStatus':0,'sortType':'create','page':1,'pageSize':20});v=r.json();v=v.get('data',v);record=next(x for x in v['list'] if str(x['articleId'])==target['public_url'].split('/')[-1]);creator={'account_id':'tencent_b','visible_row':visible[:700],'record':{k:record.get(k) for k in ['articleId','title','status','hostStatus','rejectInfo']},'checked_at':dt.datetime.now(dt.timezone.utc).isoformat()}
 print(json.dumps({'public_records':rows,'creator_b':creator},ensure_ascii=False))
finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
