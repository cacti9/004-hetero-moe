#pragma once
// Offline reader protocol. Host must validate the complete launch before any rank runs.
namespace pair_tree {
constexpr unsigned K=160, NT=72, G=11, AP=512, BP=1088;
struct Args { unsigned a,b,n,k,nt,g,rank,sem[4],xy[11][2]; };
// Metadata must describe the FINAL placed allocations, not merely requested sizes.
struct Layout { unsigned cb0,cb0_bytes,cb1,cb1_bytes,sem[4],l1_end; bool empty,zero,fresh,uniform,distinct_inputs; };
inline bool valid(const Args& a,const Layout& l) {
    if(a.k!=K || a.nt!=NT || a.n>=NT || a.g<1 || a.g>G || a.rank>=a.g ||
       a.a%64 || a.b%64 || l.cb0%64 || l.cb1%64 ||
       l.cb0_bytes!=K*AP || l.cb1_bytes!=8*BP || !l.empty || !l.zero ||
       !l.fresh || !l.uniform || !l.distinct_inputs) return false;
    unsigned long long s[6]={l.cb0,l.cb1,l.sem[0],l.sem[1],l.sem[2],l.sem[3]};
    unsigned long long z[6]={l.cb0_bytes,l.cb1_bytes,16,16,16,16};
    for(unsigned i=0;i<6;++i) {
        if((i>=2 && s[i]%16) || s[i]+z[i]>l.l1_end) return false;
        for(unsigned j=0;j<i;++j) if(s[i]<s[j]+z[j] && s[j]<s[i]+z[i]) return false;
    }
    for(unsigned i=0;i<4;++i) for(unsigned j=0;j<i;++j) if(a.sem[i]==a.sem[j]) return false;
    for(unsigned i=0;i<G;++i) {
        if(i>=a.g && (a.xy[i][0] || a.xy[i][1])) return false;
        for(unsigned j=0;j<i && i<a.g;++j)
            if(a.xy[i][0]==a.xy[j][0] && a.xy[i][1]==a.xy[j][1]) return false;
    }
    return true;
}
template<class R> void tree(R& r,const Args& a,unsigned up,unsigned go) {
    unsigned c=2*a.rank+1, count=(c<a.g)+(c+1<a.g);
    r.wait(up,count);
    if(a.rank) { r.inc((a.rank-1)/2,up); r.atomic_barrier(); r.wait(go,1); }
    if(c<a.g) r.inc(c,go);
    if(c+1<a.g) r.inc(c+1,go);
    if(count) r.atomic_barrier();
}
template<class R> void produce(R& r,const Args& a) {
    r.reserve_a(K);
    unsigned lo=a.rank*K/a.g, hi=(a.rank+1)*K/a.g;
    for(unsigned k=lo;k<hi;++k) { r.read_a(k,k); if((k-lo+1)%8==0) r.read_barrier(); }
    r.read_barrier();
    r.reserve_b(8);
    for(unsigned i=0;i<8;++i) r.read_b(i*NT+a.n,i);
    tree(r,a,0,1);
    r.read_barrier();
    for(unsigned q=1;q<a.g;++q) {
        unsigned p=(a.rank+q)%a.g, end=(p+1)*K/a.g;
        for(unsigned k=p*K/a.g;k<end;) {
            unsigned m=end-k; if(m>32) m=32;
            r.pull(p,k,m); r.read_barrier(); k+=m;
        }
    }
    tree(r,a,2,3);
    r.push_a(K); r.push_b(8);
    for(unsigned base=8;base<K;base+=8) {
        r.reserve_b(8);
        for(unsigned i=0;i<8;++i) r.read_b((base+i)*NT+a.n,i);
        r.read_barrier(); r.push_b(8);
    }
}
}
