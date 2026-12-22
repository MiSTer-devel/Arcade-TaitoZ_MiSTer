"""wt.py "CMD": send CMD to the bus_probe page, capture, and print for the w command when each write to
sprite RAM happens against the slots of the TC0370MSO at that sprite. Probes: 0 nCS, 11 SEL, 12 nWE,
13 A0, 14 A1, 16 A2, 19 OBJINT."""
import sys,time,subprocess,os,pypicorom
import numpy as np
D=os.path.expanduser("~/opt/dslogic-cli-linux-x86_64/dslogic-cli"); OUT="/tmp/wt.vcd"
r=pypicorom.open("cpua_low0"); r.start_comms(0x1fc00); time.sleep(0.25)
for c in sys.argv[1].split(";"):
    r.write((c+"\n").encode()); o=b""; e=time.time()+4
    while time.time()<e and b"\n" not in o: o+=bytes(r.read() or b"")
    print(c,o)
r.end_comms(); time.sleep(0.5)
N=("nCS","SEL","nWE","A0","A1","A2","INT")
subprocess.run([D,"-d","0","--threshold","1.5","-c","0,11,12,13,14,16,19","--name","0=nCS,11=SEL,12=nWE,13=A0,14=A1,16=A2,19=INT","-r","100M","-n",os.environ.get("WT_N","8M"),"-f","vcd","-o",OUT],capture_output=True)
ids={}; ev={k:[] for k in N}; tm=0
for line in open(OUT):
    c=line[0]
    if c=="#": tm=int(line[1:])
    elif c in "01":
        k=ids.get(line[1:].strip())
        if k: ev[k].append((tm,c=="1"))
    elif line.startswith("$var"):
        q=line.split(); ids[q[3]]=q[4]
T={k:np.array([t for t,x in ev[k]]) for k in N}; V={k:np.array([x for t,x in ev[k]]) for k in N}
def at(k,t): return V[k][np.clip(np.searchsorted(T[k],t,side="right")-1,0,len(T[k])-1)].astype(int)
rise=T["SEL"][V["SEL"]]
spr=at("A2",rise+5); word=at("A0",rise+5)|(at("A1",rise+5)<<1)
chg=np.where(np.diff(spr)!=0)[0]+1
e=ev["INT"]; pulses=[(e[i][0],e[i+1][0]) for i in range(len(e)-1) if e[i][1] and e[i+1][0]-e[i][0]>10000]
cs=T["nCS"][~V["nCS"]]; we=T["nWE"][~V["nWE"]]
import collections
hist=[collections.Counter() for i in range(8)]
for up,down in pulses:
    z=np.searchsorted(rise,down); c=chg[chg>=z-40][:10]
    w=cs[(cs>up)][:8]
    if len(w)<8 or len(c)<10 or w[-1]+2000>we[-1]: continue
    w=np.array([we[np.searchsorted(we,x)] for x in w]); k=np.searchsorted(rise,w)
    for i in range(8): hist[i][int(k[i]-c[i+1])]+=1
if len(pulses)>4:
    print("passes",sum(hist[0].values()))
    for i in range(8): print("   sprite %d: slots begun -> passes  %s"%(i+1,dict(sorted(hist[i].items()))))
    sys.exit()
for up,down in pulses[:3]:
    z=np.searchsorted(rise,down); c=chg[chg>=z-40][:10]     # arrival at sprites 0..9
    w=cs[(cs>up)][:8]; w=np.array([we[np.searchsorted(we,x)] for x in w])
    print("OBJINT low at %.3f ms. Sprite 0 starts %d slots after it. Words read in the first slots of sprite 1: %s"%(down/1e5,c[0]-z,word[c[1]:c[1]+8].tolist()))
    k=np.searchsorted(rise,w)
    print("   slots of each sprite that the chip had begun when it was written:",[int(k[i]-c[i+1]) for i in range(len(k))])
