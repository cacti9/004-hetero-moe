"""T394+ pack and placement checks. No weakening the archived IQ1_M guard."""
import os,re,pwd,json,shutil,subprocess as sp
from pathlib import Path
import iq2
lab=iq2.lab
# The service runs with HOME redirected to the private run, not the model volume.
root=Path(pwd.getpwuid(os.getuid()).pw_dir)/'p150-iq2';pack=root/iq2.name
receipt=iq2.work/'receipt.json'

def need(cond,why):
    if not cond:raise RuntimeError(why)

def pack_id():
    need(root.resolve()==root and root.stat().st_uid==os.getuid() and root.stat().st_mode&0o777==0o700,'pack directory')
    data=receipt.read_bytes();need(iq2.digest(data)==PIN,'T393 receipt')
    r=json.loads(data);need(r['sha']==iq2.sha and r['header']==iq2.headsha and r['rev']==iq2.rev and r['path']==str(pack) and r['identity']==iq2.identity(pack) and r['identity'][2]==iq2.size,'IQ2 pack identity')
    need(shutil.disk_usage(root).free>60*2**30 and root.stat().st_dev!=lab.stat().st_dev,'IQ2 storage')

def sections(flags):
    pack_id();need(flags['pack_sha256_receipt']==iq2.sha and 'SHA256 PASS '+iq2.sha in (iq2.work/'download.log').read_text(),'readback')
    s=iq2.precheck()
    with pack.open('rb') as f:
        for k in ('header','meta','experts.layout'):
            f.seek(0 if k=='header' else s[k][0]);v=(iq2.src/k).read_bytes();need(f.read(len(v))==v,k)

def homes(text,tier,verify=False):
    p=tier['primary'];r=tier['ram'];n=tier['slots'];need(8<=p<n<=49 and r==156 and tier['file']==384-p-r,'IQ2 geometry')
    fields=re.findall(r'BH homes L=(\d+) primary=(\d+) ram=(\d+) file=(\d+) card=(\d+) RAM_ranks=(\d+):54,(\d+):(\d+)',text)
    rows=[list(map(int,x)) for x in fields]
    for l in range(40):
        c=38-l%2;need(len(rows)==40 and rows[l]==[l,p,r,384-p-r-c,c,p,55+c,p+r+c-1],'IQ2 exclusive home L'+str(l))
    if verify:
        checks=[list(map(int,x)) for x in re.findall(r'BH occupancy step=(\d+) gpu=(\d+) slots=(\d+) hot=(\d+) conflicts=(\d+)',text)]
        need(checks and checks[0][1:]==[40*n,40*n,1500,0] and all(conf==0 and h==1500 and 40*p<=g<=s<=49*40 for _,g,s,h,conf in checks),'GPU occupancy')
    return rows
