import datetime as dt,fcntl,json,os,sys
from pathlib import Path
base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher')
root=base/'app/artifacts/cloud-publisher/2026-12-08/13-00/zhihu_a'
state=json.loads((root/'bridge-state.json').read_text());draft=state['draft'];native=json.loads(Path(draft['receipt_file']).read_text())
assert native['remote_id']=='2113619434573149182' and native['final_button_clicked'] is True
sys.path.insert(0,str(base/'app/src'))
from article_publisher.platforms.registry import publisher_for_platform
os.environ['ZHIHU_BROWSER_PROFILE']=str(base/'browser-profiles/zhihu_a');os.environ['ZHIHU_HEADLESS']='true';os.environ['ZHIHU_REMOTE_LOGIN']='false'
publisher=publisher_for_platform(root,'zhihu');responses=[]
allowed={'id','title','state','status','published','is_published','is_draft','is_normal','published_time','review_status','error','code','message','reason','detail','is_able_to','has_publishing_draft','type'}
def safe(value):
 if isinstance(value,list):return [safe(x) for x in value[:10]]
 if isinstance(value,dict):return {k:safe(v) for k,v in value.items() if k in allowed or (isinstance(v,(dict,list)) and k in ['data','error','permission','publish_permission','publish','errors'])}
 return value
def remember(response):
 if response.request.method=='GET' and (('/api/' in response.url and native['remote_id'] in response.url) or 'is-able-to' in response.url):
  try:responses.append({'url':response.url,'status_code':response.status,'payload':safe(response.json())})
  except Exception:pass
lock=(base/'data/locks/zhihu.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
try:
 with publisher._open_page() as page:
  # Read-only inspection: block platform writes, autosave, and submission requests.
  page.route('**/*',lambda route: route.continue_() if route.request.method in ['GET','HEAD','OPTIONS'] else route.abort())
  page.on('response',remember);page.goto(draft['edit_url'],wait_until='domcontentloaded');page.wait_for_timeout(2500)
  publisher._ensure_logged_in(page)
  result={'article_id':'2026-12-08_1300_A_zhihu','account_id':'zhihu_a','remote_id':native['remote_id'],'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),'final_button_clicked':native['final_button_clicked'],'page_url':page.url,'status_api_responses':responses,'writes_blocked':True,'query_only':True}
 (root/'query-existing-editor-status-readonly.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
 print(json.dumps(result,ensure_ascii=False))
finally:
 fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
