import datetime as dt,hashlib,json,re,sys,urllib.request,urllib.error
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
payload=json.load(sys.stdin);base=Path('/home/ubuntu/pi-workspace/quantdash-daily-publisher');out=[]
class Visible(HTMLParser):
 def __init__(self):super().__init__();self.parts=[]
 def handle_data(self,value):self.parts.append(value)
for a in payload['articles']:
 root=base/'app/artifacts/cloud-publisher/2026-12-08/15-00'/a['account_id'];state=json.loads((root/'bridge-state.json').read_text());native=json.loads(Path(state['draft']['receipt_file']).read_text());url=native['public_url']
 record={'article_id':a['article_id'],'account_id':a['account_id'],'public_url':url,'checked_at':dt.datetime.now(dt.timezone.utc).isoformat(),'verification':'anonymous_http_readonly'}
 try:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=15) as response:
   raw=response.read().decode('utf-8','replace');record.update(http_status=response.status,final_url=response.geturl())
 except urllib.error.HTTPError as error:
  raw=error.read().decode('utf-8','replace');record.update(http_status=error.code,final_url=error.geturl())
 except Exception as error:
  record['error']=type(error).__name__+': '+str(error);out.append(record);continue
 parser=Visible();parser.feed(raw);plain=unescape(''.join(parser.parts));normalize=lambda text:re.sub(r'\s+','',unescape(text))
 record.update(expected_title=a['title'],html_titles=re.findall(r'<title[^>]*>(.*?)</title>',raw,re.S|re.I),h1=re.findall(r'<h1[^>]*>(.*?)</h1>',raw,re.S|re.I),expected_title_in_visible_text=normalize(a['title']) in normalize(plain),response_sha256=hashlib.sha256(raw.encode()).hexdigest())
 if not record['expected_title_in_visible_text']:record['diagnostic_excerpt']=plain[:1000]
 out.append(record)
 (root/'public-anonymous-verification.json').write_text(json.dumps(record,ensure_ascii=False,indent=2))
print(json.dumps({'records':out},ensure_ascii=False))
