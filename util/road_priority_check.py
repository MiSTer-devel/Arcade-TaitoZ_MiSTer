#!/usr/bin/env python3
"""road_priority_check.py PRIO.txt: checks the output of road_priority.py for the board against the rule
in docs/discoveries.md: the higher value of bits 14-13 wins, and with the same value a body is over an
edge and road B is over road A."""
import re,sys
txt=open(sys.argv[1]).read().split("===== mame")[0]
blocks=re.split(r"\n(?=\S)",txt); plain={}; tot=bad=0
def bits(name):
    a=[0,0,0]; b=[0,0,0]
    m=re.match(r"([ab])(\d)_(\d+)$",name)
    if m: (a if m.group(1)=="a" else b)[int(m.group(2))]=1<<(int(m.group(3))-13)
    m=re.match(r"pri_(\d)(\d)$",name)
    if m: a=[int(m.group(1))]*3; b=[int(m.group(2))]*3
    return a,b
def word(part): return 2 if "body" in part else (0 if " L " in part else 1)
def predict(pa,pb,a,b):
    if pa=="none": return "B"
    if pb=="none": return "A"
    va,vb=a[word(pa)],b[word(pb)]
    if va!=vb: return "A" if va>vb else "B"
    ba,bb="body" in pa,"body" in pb
    return "A" if ba and not bb else "B"
for blk in blocks:
    lines=blk.split("\n"); name=lines[0].split()[0]
    if not re.match(r"(plain|[ab]\d_1[34]|pri_\d\d)$",name): continue
    rows={}
    for l in lines[1:]:
        m=re.match(r"\s+(.+?)\s+over (.+?)\s+-> (.+)",l)
        if m: rows[(m.group(1),m.group(2))]=m.group(3)
    if name=="plain": plain=dict(rows)
    full=dict(plain); full.update(rows); a,b=bits(name)
    for (pa,pb),w in full.items():
        tot+=1; p=predict(pa,pb,a,b)
        if p!=w: bad+=1; print("WRONG",name,pa,"/",pb,"board",w,"model",p)
print(tot,"pairs checked,",bad,"wrong")
