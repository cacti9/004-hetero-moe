"""CPU only. T399: seal a layer-major 2x40 subset of T384, parity peer and CPU proxy."""
import json,os,subprocess as sp,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from serial9 import bh,lab,here,transport,flags
from install_p150 import PINS,BANK,need,sha,stamp
out=lab/'.scratch/T399'

def build():
    need(not (out/'attempt').exists(),'one shot consumed')
    transport(out,'-DP150_QUALIFY_B')
    need(sha(bh/'build/brisc_bh_gsq.inc')=='0ba7a58aa1466a70da2ae20500d154fffab20034bbd126edaaa89c653566772e','firmware')
    need(sha(bh/'build/bh_gsq_quant.o')=='48cc390c6f484e0c6576abd6c0e121afbdd752a063ca167ec29b86aaa72b2860','quant')
    need(sha(here/'bh_peer.cpp')=='f4db4a3586b4c221cf276636723932259cc10a9beaf4705b797151fa09e20ddb','peer')
    need(sha(here/'peer_test.cpp')=='d8829291e08e458c9fdaab3e36f328a1a9a0b9a5d0de35386bad22ff64f9032d','proxy')
    peer=(here/'bh_peer.cpp').read_text()
    begin=peer.index('        for(int c=0;c<2;c++)')
    end=peer.index('        std::fprintf(stderr,"BH loaded',begin)
    peer=peer[:begin]+'''        require(width==2 && (mode==Mode::dma1 || mode==Mode::dual),"qualification mode");
        for(int c=mode==Mode::dual?0:1;c<2;c++) {
            // c is physical role (A=0,B=1); the constructor takes a requested-list slot.
            cards[c]=std::make_unique<Card>(mode==Mode::dual?c:0,width,true);
            auto& card=*cards[c];
            for(int l=c;l<40;l+=2) {
                require(lseek(bank.fd,off_t(l*width)*(GU+DN),SEEK_SET)>=0,"bank seek");
                for(int r=0;r<width;r++) {
                    bank.take(gu.data(),GU); bank.take(dn.data(),DN);
                    write_quarters(card.d,card.pool,(l/2)*width+r,gu,dn);
                }
            }
            card.d.check_workers();
        }
'''+peer[end:]
    need(peer.count('layer/20')==4 and peer.count('l/20')==1 and peer.count('layer%20')==1,'parity patch')
    peer=peer.replace('layer/20','layer%2').replace('l/20','l%2').replace('layer%20','layer/2')
    (out/'parity.cpp').write_text(peer)
    proxy=(here/'peer_test.cpp').read_text().split('void peer_test()')[0]
    (out/'check.cpp').write_text(proxy+(here/'qualify9.inc').read_text())
    sp.run([*flags,'-DP150_QUALIFY_B','-pthread','parity.cpp','check.cpp','device.o',bh/'build/bh_gsq_quant.o','-o','peer'],cwd=out,check=True)
    print('qualification ELF',sha(out/'peer'),flush=True)

def subset():
    need(not (out/'attempt').exists(),'one shot consumed')
    source=lab/'.scratch'/BANK
    for name,stride in [('ids.bin',4),('bank.bin',19906560)]:
        src=source/name
        before=stamp(src)
        need(before[2]==1500*stride and sha(src)==PINS[BANK+name],'T384 drift')
        with src.open('rb') as f,(out/name).open('xb') as dst:
            for layer in range(40):
                f.seek(((75*layer+1)//2)*stride)
                data=f.read(2*stride)
                need(len(data)==2*stride,'short subset')
                dst.write(data)
        need(before==stamp(src),'bank changed')
        print(name,sha(out/name),flush=True)

if __name__=='__main__':
    os.umask(0o077);out.mkdir(exist_ok=True)
    {'build':build,'subset':subset}[sys.argv[1]]()
