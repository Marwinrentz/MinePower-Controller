"""Rechenzeit und Ruckler beim Öffnen von „Mehr“ und beim Seitenwechsel, zwei Stände im Wechsel.

    python e2e/perf_menu.py [port_a port_b]     (Vorschau-Server mit je einem Build)

Nur bei ruhigem Rechner aussagekräftig; „load“ steht am Ende.
"""
import collections
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from playwright.sync_api import sync_playwright
from mock import Mock
from shots import launch, phone_context
A, B = (int(x) for x in sys.argv[1:3]) if len(sys.argv) > 2 else (5179, 5178)
R=collections.defaultdict(list)
REC="""(sel)=>new Promise(d=>{const f=[];const t0=performance.now();let l=t0;document.querySelector(sel).click();const k=()=>{const n=performance.now();f.push(n-l);l=n;if(n-t0<700)requestAnimationFrame(k);else d([Math.max(...f),f.filter(x=>x>34).length])};requestAnimationFrame(k)})"""
with sync_playwright() as p:
    b=launch(p,"chromium")
    for i in range(int(os.environ.get('N','6'))):
        for v in ((A, B) if i % 2 else (B, A)):
            c=phone_context(b,"iphone15","light"); page=c.new_page(); page.emulate_media(reduced_motion="no-preference"); Mock(page,"all_devices",theme="light")
            page.goto(f"http://localhost:{v}/",wait_until="networkidle"); page.wait_for_timeout(1500)
            s=c.new_cdp_session(page); s.send("Performance.enable"); s.send("Emulation.setCPUThrottlingRate",{"rate":4})
            for n,sel in [("Mehr auf",".tab-more"),("Mehr zu",".msheet-backdrop"),("Mehr auf",".tab-more"),("Mehr zu",".msheet-backdrop"),("Waerme",".tab[href='/warmwasser']"),("Uebersicht",".tab[href='/']")]:
                m=lambda:{x["name"]:x["value"] for x in s.send("Performance.getMetrics")["metrics"]}["TaskDuration"]*1000
                a=m(); mx,rk=page.evaluate(REC,sel); R[n,v].append((m()-a,mx,rk)); page.wait_for_timeout(500)
            c.close()
for k,v in sorted(R.items()): print(k,len(v),"Rechenzeit/max/Ruckler median",[round(st.median(x)) for x in zip(*v)],"min",[round(min(x)) for x in zip(*v)],flush=True)
print("load",os.getloadavg(),flush=True)
os._exit(0)
