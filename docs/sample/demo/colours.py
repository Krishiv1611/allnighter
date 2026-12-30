import re,sys
from pathlib import Path
L=dict(canvas="#ffffff",subtle="#f5f9ff",inset="#e8f0fe",overlay="#ffffff",line="#d3def2",**{"line-soft":"#e5ecf9"},control="#7486aa",text="#16213d",muted="#526080",link="#1558e0",**{"link-soft":"#e1ecff"},main="#1d63ed",**{"main-over":"#154fc8","main-text":"#ffffff"},good="#0b7a43",**{"good-soft":"#d9f8e5"},warn="#965000",**{"warn-soft":"#fff0cc"},bad="#c62828",**{"bad-soft":"#ffe6e3"},done="#0b7a43",**{"done-soft":"#d9f8e5"},coral="#b83a1b",**{"coral-soft":"#ffe5db"})
D=dict(canvas="#111a30",subtle="#18233f",inset="#0c1426",overlay="#1f2c4d",line="#34466f",**{"line-soft":"#25345a"},control="#7d90bd",text="#f3f6ff",muted="#b0bddb",link="#8dbaff",**{"link-soft":"#1e3a70"},main="#6aa3ff",**{"main-over":"#8dbaff","main-text":"#08122b"},good="#62e0a1",**{"good-soft":"#134430"},warn="#ffc75f",**{"warn-soft":"#4a360d"},bad="#ffa59c",**{"bad-soft":"#582423"},done="#62e0a1",**{"done-soft":"#134430"},coral="#ffab8f",**{"coral-soft":"#56291b"})
def lum(h):
    v=[int(h[i:i+2],16)/255 for i in (1,3,5)]; v=[x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in v]; return .2126*v[0]+.7152*v[1]+.0722*v[2]
def c(a,b):
    a,b=sorted((lum(a),lum(b)),reverse=True); return (a+.05)/(b+.05)
for n,t in (("light",L),("dark",D)):
    bg=[t[k] for k in ("canvas","subtle","inset","overlay")]; low=[]
    for k in ("text","muted","link","good","warn","bad","done","coral"):
        w=min(c(t[k],b) for b in bg+([t[k+"-soft"]] if k+"-soft" in t else [t[x] for x in t if x.endswith("-soft") and x!="line-soft"])); low.append((round(w,2),k)); assert w>=4.5,(n,k,w)
    m=c(t["main"],t["main-text"]); o=min(c(t["control"],b) for b in bg); assert m>=4.5,(n,m); assert o>=3,(n,o); print(n,sorted(low)[:4],"button",round(m,2),"edges",round(o,2))
def block(t): return ";".join(f"--{k}:{v}" for k,v in t.items())
s=Path("style.css").read_text(encoding="utf-8"); i=s.index("*{box-sizing")
Path("style.css").write_text(f''':root{{{block(L)};
  --night:linear-gradient(90deg,#2f6bff,#c2479e 60%,#ee5f12);--track:var(--inset);--dawn:linear-gradient(115deg,#e6f0ff,#f4f1ff 45%,#ffeee2 85%,#ffe6d6);
  --shadow:0 1px 2px rgb(30 60 130/.08),0 14px 36px rgb(30 60 130/.16);color-scheme:light;
  --sans:"Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,sans-serif;--mono:"Cascadia Code","Cascadia Mono",Consolas,ui-monospace,Menlo,monospace}}
[data-theme=dark]{{{block(D)};
  --night:linear-gradient(90deg,#6aa3ff,#e58ac6 60%,#ff9a4d);--track:var(--line-soft);--dawn:linear-gradient(115deg,#1b2f5e,#2c2a57 55%,#4c2c3c);--shadow:0 14px 40px rgb(3 8 24/.6);color-scheme:dark}}
'''+s[i:],encoding="utf-8",newline="\n")
