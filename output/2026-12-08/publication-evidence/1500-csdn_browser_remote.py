import datetime as dt,fcntl,json,os,sys
from pathlib import Path
payload=json.load(sys.stdin);base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher');sys.path.insert(0,str(base/'app/src'))
from article_publisher.platforms.registry import publisher_for_platform
rows=[]
for a in payload['articles']:
 root=base/'app/artifacts/cloud-publisher/2026-12-08/15-00'/a['account_id'];state=json.loads((root/'bridge-state.json').read_text());native=json.loads(Path(state['draft']['receipt_file']).read_text())
 os.environ['CSDN_BROWSER_PROFILE']=str(base/'browser-profiles'/a['account_id']);os.environ['CSDN_HEADLESS']='true';os.environ['CSDN_REMOTE_LOGIN']='false'
 record={'article_id':a['article_id'],'account_id':a['account_id'],'public_url':native['public_url'],'status':'unknown','query_only':True,'final_button_clicked':native['final_button_clicked'],'verification':'anonymous_browser_not_confirmed'}
 lock=(base/'data/locks/csdn.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 try:
  publisher=publisher_for_platform(root,'csdn')
  with publisher._open_page() as existing:
   browser=existing.context.browser
   if browser is None:
    record['detail']='Existing adapter browser does not expose an isolated anonymous context; no claim of public verification'
   else:
    context=browser.new_context()
    try:
     context.route('**/*',lambda route: route.continue_() if route.request.method in ['GET','HEAD','OPTIONS'] else route.abort())
     page=context.new_page();response=page.goto(native['public_url'],wait_until='domcontentloaded',timeout=30000);page.wait_for_timeout(1500)
     body=page.locator('body').inner_text(timeout=10000);title=page.title()
     security=('安全验证' in title or 'Security Verification' in title)
     restrictive=[x for x in ['仅自己可见','审核中','审核未通过','文章不存在','文章已删除'] if x in body[:3000]]
     record.update(http_status=response.status if response else None,final_url=page.url,page_title=title,expected_title_in_visible_text=a['title'] in body,security_verification=security,restrictive_markers=restrictive,anonymous_context=True)
     if record['http_status']==200 and record['expected_title_in_visible_text'] and not security and not restrictive:
      record.update(status='published',verification='live_anonymous_browser_page')
     else:record['diagnostic_excerpt']=body[:700]
    finally:context.close()
 except Exception as error:record['detail']=type(error).__name__+': '+str(error)
 finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
 record['checked_at']=dt.datetime.now(dt.timezone.utc).isoformat();rows.append(record);(root/'cloud-anonymous-browser-public-query.json').write_text(json.dumps(record,ensure_ascii=False,indent=2))
print(json.dumps({'records':rows},ensure_ascii=False))
