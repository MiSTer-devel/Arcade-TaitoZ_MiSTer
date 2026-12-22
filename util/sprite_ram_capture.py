"""sp.py OUT SAMPLES RATE "COMMAND;COMMAND" [...]: send commands to the bus_probe page, capture the sprite RAM probes as spr/OUT.vcd"""
import sys,time,subprocess,os,pypicorom
D=os.path.expanduser("~/opt/dslogic-cli-linux-x86_64/dslogic-cli"); C=os.path.expanduser("~/sci_ramtest/spr"); os.makedirs(C,exist_ok=True)
NAMES="0=nCS,1=RW,2=nDS,3=Q2,4=P11,5=Q1,6=nDTACK,7=D1,8=CK1,9=nPRE2,10=D2,11=SEL,12=nWE,13=A0,14=A1,15=PCLK,16=A2,17=A3,18=A10,19=OBJINT"
r=pypicorom.open("cpua_low0"); a=sys.argv[1:]
while a:
    out,n,rate,cmds=a[:4]; a=a[4:]
    for cmd in cmds.split(";"):
        r.start_comms(0x1fc00); time.sleep(0.3); ok=False
        for t in range(3):
            r.write((cmd+"\n").encode()); o=b""; e=time.time()+4
            while time.time()<e and b"\n" not in o: o+=bytes(r.read() or b"")
            if o==b"OK\n": ok=True; break
            print(cmd,"answer",o)
        r.end_comms(); time.sleep(0.3)
    p=subprocess.run([D,"-d","0","--threshold","1.5","-c","0-14,16-19","--name",NAMES,"-r",rate,"-n",n,"-f","vcd","-v","-o",f"{C}/{out}.vcd"],capture_output=True,text=True)
    print(cmds,out,p.returncode,p.stderr.strip().splitlines()[-2:],os.path.exists(f"{C}/{out}.vcd") and os.path.getsize(f"{C}/{out}.vcd"))
