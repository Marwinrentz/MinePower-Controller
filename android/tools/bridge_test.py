"""Prüft bridge.js in Chrome gegen die echte Oberfläche.

Vorher: Frontend bauen, nach backend/static kopieren und
ios/tools/demo-server.sh 18080 starten. Dann:

    uv run --with playwright python android/tools/bridge_test.py
"""
import json,base64,os
from playwright.sync_api import sync_playwright
U='http://127.0.0.1:18080'
bridge=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'../app/src/main/assets/bridge.js')).read()
fake="""window.MinePowerApp={log:[],postMessage(s){const m=JSON.parse(s);this.log.push(m);
 if(m.type==='file'||m.type==='file-data')setTimeout(()=>this.onmessage({data:'next'}),5)}};"""
R=[]
def ok(n,c,x=''): R.append(c); print('OK ' if c else 'FEHLER',n,x)
with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome',args=['--no-sandbox'])
    c=b.new_context(viewport={'width':390,'height':844},device_scale_factor=2,is_mobile=True,has_touch=True,locale='de-DE',
      user_agent='Mozilla/5.0 (Linux; Android 16; wv) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36')
    c.add_init_script(fake+bridge+"\nwindow.__minepower && window.__minepower.insets(40,0,24,0);")
    g=c.new_page(); g.set_default_timeout(10000); errs=[]; g.on('pageerror',lambda e:errs.append(str(e)))
    r=c.request.post(U+'/api/auth/login',data={'email':'demo@minepower.de','password':'demo1234'}).json()
    g.goto(U+'/login'); g.evaluate("r=>{localStorage.mp_token=r.token;localStorage.mp_user=JSON.stringify(r.user)}",r)
    g.goto(U+'/'); g.wait_for_selector('.hd-list',timeout=20000); g.wait_for_timeout(2500)
    log=lambda:g.evaluate("window.MinePowerApp.log")
    ok('Raender',g.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--safe-top')")=='40px')
    ok('Thema gemeldet',log()[0]=={'type':'theme','dark':False},log()[:1])
    if g.query_selector('.msheet-root:not(.idle)'): ok('Hinweisblatt zu',g.evaluate("window.__minepower.back()")); g.wait_for_timeout(600)
    ok('Zurueck ohne Blatt',g.evaluate("window.__minepower.back()")==False)
    g.click('.tab-more'); g.wait_for_timeout(700)
    ok('Zurueck schliesst Blatt',g.evaluate("window.__minepower.back()")==True); g.wait_for_timeout(700)
    ok('Blatt ist zu',g.evaluate("window.__minepower.back()")==False)
    g.evaluate("document.documentElement.dataset.theme='dark'"); g.wait_for_timeout(100); ok('Dunkel gemeldet',log()[-1].get('dark')==True)
    def dl(sel,want):
        n=len(log()); g.locator(sel).first.click()
        for _ in range(60):
            g.wait_for_timeout(200); L=log()[n:]
            if any(m['type']=='file-end' for m in L): break
        d=b''.join(base64.b64decode(m['data']) for m in L if m['type']=='file-data'); return [m for m in L if m['type']=='file'],d
    g.goto(U+'/statistik'); g.wait_for_timeout(2500)
    for t in ['Verlauf (CSV)','CSV herunterladen']:
        f,d=dl(f'button:has-text("{t}")',t); ok('Download '+t,bool(f) and f[0]['name'].endswith('.csv') and len(d)>50,(f,len(d),d[:40]))
    # großer Blob: Stücke fügen sich exakt zusammen
    h=g.evaluate("""async()=>{const u=new Uint8Array(1500001);for(let i=0;i<u.length;i++)u[i]=(i*31)&255;const l=window.MinePowerApp.log;l.length=0;
      const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([u]));a.download='x.bin';a.click();URL.revokeObjectURL(a.href);
      while(!l.some(m=>m.type==='file-end'))await new Promise(r=>setTimeout(r,20));
      const o=[];for(const m of l)if(m.type==='file-data')for(const c of atob(m.data))o.push(c.charCodeAt(0));return o.length===u.length&&o.every((v,i)=>v===u[i])}""")
    ok('Gross, Byte fuer Byte',h)
    ok('keine Seitenfehler',not errs,errs)
    print(f'{sum(R)} von {len(R)} bestanden', flush=True)
    os._exit(0 if all(R) else 1)
