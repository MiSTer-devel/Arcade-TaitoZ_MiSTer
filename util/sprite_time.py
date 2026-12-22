"""sz.py: time that the TC0370MSO stays at a sprite, for a list of sprites. Needs the bus_probe page and the
probes SEL (11), A0 (13), A1 (14), A2 (16) and OBJINT (19). Prints the slots between changes of A2."""
import sys,time,subprocess,os,collections,json,pypicorom
import numpy as np
D=os.path.expanduser("~/opt/dslogic-cli-linux-x86_64/dslogic-cli"); OUT="/tmp/sz.vcd"
r=pypicorom.open("cpua_low0")
def send(cmd):
    r.start_comms(0x1fc00); time.sleep(0.25); ok=False
    for t in range(3):
        r.write((cmd+"\n").encode()); o=b""; e=time.time()+4
        while time.time()<e and b"\n" not in o: o+=bytes(r.read() or b"")
        if o==b"OK\n": ok=True; break
    r.end_comms(); time.sleep(0.25); return ok
def capture():
    p=subprocess.run([D,"-d","0","--threshold","1.5","-c","11,13,14,16,19","--name","11=SEL,13=A0,14=A1,16=A2,19=INT","-r","100M","-n","7M","-f","vcd","-o",OUT],capture_output=True,text=True)
    ids={}; ev={k:[] for k in ("SEL","A0","A1","A2","INT")}; tm=0
    for line in open(OUT):
        c=line[0]
        if c=="#": tm=int(line[1:])
        elif c in "01":
            k=line[1:].strip()
            if k in ids: ev[ids[k]].append((tm,c=="1"))
        elif line.startswith("$var"):
            q=line.split(); ids[q[3]]=q[4]
    return ev
def measure(ev):
    rise=np.array([t for t,x in ev["SEL"] if x]); a2=np.array([t for t,x in ev["A2"]])
    it=[t for t,x in ev["INT"]]; 
    # INT pulses longer than 100 us
    e=ev["INT"]; fall=[e[i+1][0] for i in range(len(e)-1) if e[i][1] and e[i+1][0]-e[i][0]>10000]
    if not fall: return "no OBJINT"
    start=fall[0]; a2=a2[a2>start+100]
    if len(a2)<3: return "A2 does not change: more than %d slots"%(np.searchsorted(rise,rise[-1])-np.searchsorted(rise,start))
    n=np.diff(np.searchsorted(rise,a2))
    first=np.searchsorted(rise,a2[0])-np.searchsorted(rise,start)
    c=collections.Counter(n.tolist()).most_common(4)
    return "slots per sprite %s  (first change %d slots after OBJINT fell, %d sprites seen)"%(c,first,len(n))
for label,cmds in json.load(open(sys.argv[1])):
    ok=all(send(c) for c in cmds)
    print("%-34s %s"%(label, measure(capture()) if ok else "command failed"),flush=True)
