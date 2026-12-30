// Inside BhP150Peer::State. Cards, IDs and ownership are immutable until shutdown.
// Twenty-four MiB per worker incl. I/O scratch; two 15-expert stripes (570 MiB).
// Overlap next stripe (even across cards) but never use concurrent MMIO writers.
    std::shared_future<void> loading;
    static constexpr size_t stripe=15, extent=4ull*622080, rec=GU+DN;
    static_assert(extent*8==rec && rec%4096==0);
    struct Stripe {
        std::unique_ptr<uint8_t[]> data{new uint8_t[stripe*rec]};
        double read[4]{},pack[4]{};
    };
    struct Batch {int layer,card,rank,first,count;};
    void load10(const std::shared_ptr<Input>& bank,Clock::time_point t0) {
        constexpr int ndev=
#ifdef P150_DUAL
            2;
#else
            1;
#endif
        const bool audit=std::getenv("BH_VERIFY")!=nullptr;
        const int fd=bank->fd;
        int fl=fcntl(fd,F_GETFL);require(fl>=0 && fcntl(fd,F_SETFL,fl|O_DIRECT)==0,"direct bank");
        std::vector<Batch> jobs;
        int per[2]{},total=0;
        for(int l=0;l<L;l++) {
            const int c=l%ndev,count=first(l+1)-first(l);
            require(total==first(l) && count==(ndev==2?75:38-(l%2)),"layer offset");
            if(ndev==2) {
                require(per[c]==(l/2)*75,"parity offset");
                std::fprintf(stderr,"BH parity L=%d slot=%d first=%d count=%d\n",l,c,per[c],count);
            }
            for(int r=0;r<count;r+=int(stripe)) {
                int n=std::min(count-r,int(stripe));jobs.push_back({l,c,total,per[c],n});per[c]+=n;total+=n;
            }
        }
        require(total==ndev*1500 && per[0]==1500 && per[1]==(ndev-1)*1500,"resident count");
        Stripe buf[2];
        auto prepare=[&](size_t i) {
            auto& dst=buf[i%2];auto j=jobs[i];auto& card=*cards[j.card];
            std::future<void> work[4];
            for(int k=0;k<4;k++) work[k]=std::async(std::launch::async,[&,k] {
                std::unique_ptr<uint8_t,decltype(&std::free)> src(static_cast<uint8_t*>(std::aligned_alloc(4096,rec)),std::free);
                require(bool(src),"bank buffer");
                for(int r=k;r<j.count;r+=4) {
                    auto t=Clock::now();ssize_t done;
                    do done=pread(fd,src.get(),rec,off_t(j.rank+r)*rec);while(done<0 && errno==EINTR);
                    require(done==ssize_t(rec),"short direct bank read");
                    auto u=Clock::now();dst.read[k]+=std::chrono::duration<double>(u-t).count();
                    auto* image=dst.data.get()+size_t(r)*extent;
                    fill10(card.pool,src.get(),image,stripe*extent);
                    if(audit && (j.rank+r==first(j.layer) || j.rank+r+1==first(j.layer+1))) {
                        std::vector<uint8_t> ref(rec,0xa5),gu(src.get(),src.get()+GU),dn(src.get()+GU,src.get()+rec);
                        // Thread-local override redirects ONLY legacy slot stores to eight host slices.
                        struct Reset {~Reset(){sink10=nullptr;}} reset;
                        sink10=ref.data();write_quarters(card.d,card.pool,0,gu,dn);
                        for(int ch=0;ch<8;ch++) require(!std::memcmp(ref.data()+ch*extent,image+ch*stripe*extent,extent),"legacy bytes mismatch");
                        std::fprintf(stderr,"BH BYTE L=%d slot=%d rank=%d bytes=%zu channels=8\n",j.layer,j.card,j.rank+r,rec);
                    }
                    dst.pack[k]+=std::chrono::duration<double>(Clock::now()-u).count();
                }
            });
            for(auto& f:work)f.get();
        };
        double stall=0,wire=0;
        auto next=std::async(std::launch::async,prepare,0);
        for(size_t i=0;i<jobs.size();i++) {
            auto t=Clock::now(); next.get();stall+=std::chrono::duration<double>(Clock::now()-t).count();
            if(i+1<jobs.size()) next=std::async(std::launch::async,prepare,i+1);
            const auto j=jobs[i];auto& card=*cards[j.card];auto& pool=card.pool;
            require(j.first>=0 && j.first+j.count<=1500 && size_t(j.first+j.count)*4<=pool.max_slots,"pool range");
            t=Clock::now();
            for(int ch=0;ch<8;ch++) card.d.write_dram(ch,pool.pool_base+j.first*extent,
                       buf[i%2].data.get()+ch*stripe*extent,j.count*extent);
            wire+=std::chrono::duration<double>(Clock::now()-t).count();
        }
        double io=0,pack=0;for(auto& b:buf)for(int k=0;k<4;k++){io+=b.read[k];pack+=b.pack[k];}
        for(auto& c:cards)if(c)c->d.check_workers();
        std::fprintf(stderr,"BH global layers=40 experts=%d stall_s=%.3f workers_read_s=%.3f workers_pack_s=%.3f write_s=%.3f\n",total,stall,io,pack,wire);
        std::fprintf(stderr,"BH loaded width=%d bytes=%zu seconds=%.3f\n",width,size_t(total)*rec,std::chrono::duration<double>(Clock::now()-t0).count());
    }
    void wait10() { loading.get(); }
