"""Hausszene zerlegen: Grundbild + je Gerät ein weich maskierter Ausschnitt (volle Bildkoordinaten in layout.json → home.cuts)."""
import numpy as np, os, json
from PIL import Image
from scipy import ndimage as nd
R=os.path.expanduser('~/tmp/v/r/'); O=os.path.expanduser('~/MinePower-Controller/frontend/src/assets/home/'); os.makedirs(O,exist_ok=True)
LP=os.path.expanduser('~/MinePower-Controller/frontend/src/assets/scenes/layout.json')
BOX={"ac":(110,46,129,62.6),"battery":(96,62.6,111.2,87),"water":(111.2,62.6,136,87),"car":(22,59,76.5,93),"hp":(79.5,75.5,103.5,104.5)}
im={k:np.array(Image.open(R+f'home_{k}.png').convert('RGBA')).astype(np.float32) for k in ("base_day","full_day","base_night","full_night")}
H,W=im["base_day"].shape[:2]; k=W/156
d=np.maximum(np.abs(im["base_day"]-im["full_day"]).max(2),2*np.abs(im["base_night"]-im["full_night"]).max(2))
d=nd.gaussian_filter(d,1.5)
# Wärmepumpe: nur Tagbild, ohne weiche Schatten im Rasen – sonst verdeckt der Ausschnitt Leitungen
dhp=nd.gaussian_filter(np.abs(im["base_day"]-im["full_day"]).max(2),1.0)
cuts={}
for n,(x0,y0,x1,y1) in BOX.items():
    box=np.zeros((H,W),bool); X0,Y0,X1,Y1=[int(v*k) for v in (x0,y0,x1,y1)]; box[Y0:Y1,X0:X1]=True
    yy,xx=np.mgrid[0:H,0:W]/k
    # Vorderkante des Technikraums trennt ihn von Rasen und Wärmepumpe
    front=np.where(xx<116.1,75.5+(xx-96.2)*0.578,87.1-(xx-116.1)*0.578)+0.25
    if n in("water","battery"): box&=yy<front
    if n=="hp": box&=yy>front+0.3
    m=nd.binary_closing(((dhp>48) if n=="hp" else (d>12))&box,iterations=6)
    lab,cnt=nd.label(m)          # nur zusammenhängende große Teile, keine Lichtreflexe im Rasen
    if cnt: m=np.isin(lab,1+np.flatnonzero(nd.sum(m,lab,range(1,cnt+1))>900))
    m=nd.binary_dilation(m,iterations=5)&box
    a=np.clip(nd.gaussian_filter(m.astype(np.float32),4)*2-1,0,1) if False else np.clip(nd.gaussian_filter(nd.binary_erosion(m,iterations=2).astype(np.float32),3),0,1)
    cuts[n]=[round(X0/k,3),round(Y0/k,3),round((X1-X0)/k,3),round((Y1-Y0)/k,3)]
    for t in ("day","night"):
        f=im["full_"+t].copy(); f[...,3]*=a
        Image.fromarray(f[Y0:Y1,X0:X1].astype(np.uint8)).save(O+f'{n}_{t}.webp',quality=84,alpha_quality=90,method=6)
# Freileitung läuft zum Bildrand weich aus
fade=np.clip((156-np.mgrid[0:H,0:W][1]/k)/11,0,1); fade[int(62*k):]=1
for t in ("day","night"): im["base_"+t][...,3]*=fade
for t in ("day","night"): Image.fromarray(im["base_"+t].astype(np.uint8)).save(O+f'base_{t}.webp',quality=82,alpha_quality=90,method=6)
L=json.load(open(LP)); L["home"]["cuts"]=cuts; json.dump(L,open(LP,'w'),ensure_ascii=False,indent=1)
