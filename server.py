import os
import json, re, threading, time
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
URL='https://www.minhngoc.net.vn/xo-so-truc-tiep/mien-bac.html'
ROOT=Path(__file__).parent
LABELS=['ĐB','nhất','nhì','ba','tư','năm','sáu','bảy']; COUNTS=[1,1,2,6,4,6,3,4]; WIDTHS=[5,5,5,5,4,4,3,2]
state={'date':'','numbers':[None]*27,'status':'Đang khởi động','checked':None}; lock=threading.Lock()
def parse(text,day):
    date=datetime.fromisoformat(day).strftime('%d/%m/%Y')
    # Only accept the northern result block explicitly dated today, not yesterday's fallback.
    blocks=re.split(r'(?i)TRỰC TIẾP XỔ SỐ Miền Bắc\s*[-–:]?\s*',text)
    for block in blocks[1:]:
        if not block.lstrip().startswith(date): continue
        block=block.split('Normal')[0]
        pattern=r'(?im)^\s*Giải\s+(ĐB|đặc biệt|nhất|nhì|ba|tư|năm|sáu|bảy)\s*'
        parts=re.split(pattern,block); out=[None]*27
        for label,body in zip(parts[1::2],parts[2::2]):
            label=label.lower(); i=0 if label in ('đb','đặc biệt') else LABELS.index(label)
            # Reject unexpected extra numeric tokens rather than shift positions.
            body=body.split('Chục Số')[0]; tokens=re.findall(r'(?<!\d)\d+(?!\d)',body)
            if len(tokens)==COUNTS[i] and all(len(x)==WIDTHS[i] for x in tokens):
                start=sum(COUNTS[:i]); out[start:start+COUNTS[i]]=tokens
        if any(out): return out
    return [None]*27

def worker():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True); page=browser.new_page(); loaded=False; last=0
        while True:
            now=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')); day=now.date().isoformat(); active= (18,15)<=(now.hour,now.minute)<=(18,45)
            try:
                if not loaded or (active and time.monotonic()-last>60):
                    page.goto(URL,wait_until='domcontentloaded',timeout=25000); loaded=True; last=time.monotonic()
                nums=parse(page.locator('body').inner_text(),day)
                with lock:
                    state.update(date=day,numbers=nums,status='Đủ 27 số – cần đối chứng' if all(nums) else 'Đang theo dõi' if active else 'Ngoài giờ LIVE / chờ kết quả',checked=now.isoformat())
            except Exception as e:
                loaded=False
                with lock: state.update(status='Lỗi nguồn: '+str(e)[:180],checked=now.isoformat())
            time.sleep(5 if active else 60)
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(ROOT),**kw)
    def do_GET(self):
        if self.path.split('?')[0]=='/api/live':
            with lock: data=json.dumps(state,ensure_ascii=False).encode()
            self.send_response(200); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data)
        else: super().do_GET()
if __name__=='__main__':
    threading.Thread(target=worker,daemon=True).start(); print('Listening on port '+os.environ.get('PORT','8765'), flush=True); ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8765'))),Handler).serve_forever()
