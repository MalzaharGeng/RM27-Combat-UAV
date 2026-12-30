"""Windows launcher. Start manually, listen only on Windows loopback, and talk to WSL via stdio."""
import os,time,json,secrets,sys,threading,subprocess as sp,webbrowser,urllib.request,ctypes,logging,atexit
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
D=Path(__file__).resolve().parent
os.chdir(D)
logging.basicConfig(filename=str(D/'desktop.log'),encoding='utf8',level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
WSL=['wsl.exe','-d','Ubuntu-26.04','--cd','~/rm27-station-v260','-e','python3','-Bu','bridge.py']
state=D/'window.json'
PORT=0
token=secrets.token_urlsafe(30)
pipe=None
lock=threading.Lock()
def call(args):
 global pipe
 with lock:
  if pipe is None or pipe.poll()!=None:
   with (D/'wsl.log').open('a') as errors:
    pipe=sp.Popen(WSL,stdin=sp.PIPE,stdout=sp.PIPE,stderr=errors,creationflags=sp.CREATE_NO_WINDOW)
  pipe.stdin.write((json.dumps(args)+'\n').encode());pipe.stdin.flush()
  data=pipe.stdout.readline()
  if not data:raise RuntimeError('WSL 连接中断，请检查 Ubuntu-26.04 和 wsl.log。')
  obj=json.loads(data)
  if args['op'] in ('folder','export') and 'result' in obj:
   p=Path(r'\\wsl.localhost\Ubuntu-26.04'+obj['result'].replace('/','\\'))
   os.startfile(str(p))
  return obj
def studio_windows():
 from ctypes import wintypes as wt
 u=ctypes.windll.user32
 found=[]
 @ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
 def enum(h,_):
  if not u.IsWindowVisible(h):return True
  title=ctypes.create_unicode_buffer(256);cls=ctypes.create_unicode_buffer(80)
  u.GetWindowTextW(h,title,256);u.GetClassNameW(h,cls,80)
  if title.value=='RM27 · Flight Lab v1.5.0 · 无人机仿真调试中心' and cls.value=='Chrome_WidgetWin_1':found.append(h)
  return True
 u.EnumWindows(enum,0)
 return found
def show_window(h):
 from ctypes import wintypes as wt
 u=ctypes.windll.user32;h=wt.HWND(h)
 if u.IsHungAppWindow(h):return False
 if u.IsIconic(h):u.ShowWindow(h,9)
 if not u.MonitorFromWindow(h,0):
  w=min(1380,u.GetSystemMetrics(0)-64);height=min(900,u.GetSystemMetrics(1)-100)
  u.SetWindowPos(h,0,24,24,w,height,0x40)
 u.BringWindowToTop(h);u.SetForegroundWindow(h)
 visible=bool(u.IsWindowVisible(h) and not u.IsIconic(h) and u.MonitorFromWindow(h,0))
 logging.info('studio window restored: %s',visible)
 return visible
def launch(url,view,reuse=False):
 before=studio_windows()
 if reuse and view=='home':
  for h in before:
   if show_window(h):return
 url+='?view='+view
 exe=Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe'
 if exe.exists():
  try:
   flags=sp.STARTUPINFO()
   flags.dwFlags|=sp.STARTF_USESHOWWINDOW;flags.wShowWindow=1
   sp.Popen([exe,'--app='+url,'--window-size=1380,900','--no-first-run','--user-data-dir='+str(D/'RM27StudioEdge')],startupinfo=flags)
   for _ in range(70):
    time.sleep(.15)
    for h in studio_windows():
     if h not in before and show_window(h):return
  except OSError:logging.exception('Edge launch failed')
 logging.warning('Using browser fallback')
 os.startfile(url)
def existing():
 try:
  url=json.loads(state.read_text())['url']
  if not url.startswith('http://127.0.0.1:'):return
  with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url+'ping',timeout=2) as f:
   if f.read()==b'RM27':return url
 except Exception:pass
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def reply(self,data,mime='application/json; charset=utf-8'):
  if not isinstance(data,bytes):data=json.dumps(data).encode()
  self.send_response(200);self.send_header('Content-Type',mime)
  self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer')
  self.send_header('X-Frame-Options','DENY')
  self.send_header('Content-Length',str(len(data)));self.end_headers()
  try:self.wfile.write(data)
  except OSError:pass
 def valid(self):
  return self.headers.get('Host')==f'127.0.0.1:{PORT}' and self.path.startswith('/'+token+'/')
 def do_GET(self):
  if not self.valid():return self.send_error(404)
  p=self.path.split('?')[0].split('/')[-1]
  if p=='ping':return self.reply(b'RM27','text/plain')
  if p=='':p='index.html'
  mime={'index.html':'text/html','style.css':'text/css','app.js':'text/javascript','review.js':'text/javascript','review.css':'text/css'}.get(p)
  if not mime:return self.send_error(404)
  self.reply((D/p).read_bytes(),mime+'; charset=utf-8')
 def do_POST(self):
  global last
  if not self.valid() or self.headers.get('Origin')!=f'http://127.0.0.1:{PORT}' or self.path!='/'+token+'/api':return self.send_error(403)
  last=time.monotonic()
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<128000:raise ValueError('请求过长')
   a=json.loads(self.rfile.read(n))
   if a['op']=='guide':
    os.startfile(str(D/'使用说明.txt'));return self.reply({'result':True})
   self.reply(call(a))
  except Exception as e:
   logging.exception('RPC');self.reply({'error':str(e)})
def main():
 global PORT,last
 logging.info('startup pid=%d parent=%d root=%s',os.getpid(),os.getppid(),D)
 view=sys.argv[1] if len(sys.argv)>1 and sys.argv[1] in ('home','logs','history','tune','full','check','tests') else 'home'
 url=existing()
 if url:
  if '--server' not in sys.argv:launch(url,view,True)
  return
 server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
 PORT=server.server_port;url=f'http://127.0.0.1:{PORT}/{token}/'
 state.write_text(json.dumps(dict(url=url,pid=os.getpid())))
 last=time.monotonic()
 if '--server' not in sys.argv:
  threading.Thread(target=launch,args=(url,view),daemon=True).start()
 server.timeout=2
 try:
  while time.monotonic()-last<240:
   server.handle_request()
 finally:
  server.server_close()
  if pipe is not None:pipe.stdin.close()
  if state.exists() and json.loads(state.read_text())['pid']==os.getpid():state.unlink()
if __name__=='__main__':
 try:main()
 except Exception as e:
  logging.exception('startup')
  ctypes.windll.user32.MessageBoxW(0,str(e),'RM27',16)
