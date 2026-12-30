        // Source stride = 75, resident stride = 38 then 37. Even layers get
        // the extra slot. Never infer the device ordinal from the layer.
        require(width==75 && mode==Mode::dma0,"only the full bank on card 0");
        cards[0]=std::make_unique<Card>(0,width,true);
        auto& card=*cards[0];
        constexpr off_t record=GU+DN;
        int loaded=0;
        double io=0,pack_write=0;
        for(int l=0;l<L;l++) {
            int count=38-(l&1);
            const off_t base=off_t(l)*width*record;
            require(lseek(bank.fd,base,SEEK_SET)==base && loaded==first(l),"global bank offset");
            for(int r=count;r<width;++r) slots[l][ids[l*width+r]]=-1;
            for(int r=0;r<count;r++) {
                auto start=Clock::now();
                // Hint the next weight while loading this one. No second bank or I/O thread.
                if(r+1<count) posix_fadvise(bank.fd,base+(r+1)*record,record,POSIX_FADV_WILLNEED);
                bank.take(gu.data(),GU); bank.take(dn.data(),DN);
                auto ready=Clock::now();
                write_quarters(card.d,card.pool,loaded++,gu,dn);
                io+=std::chrono::duration<double>(ready-start).count();
                pack_write+=std::chrono::duration<double>(Clock::now()-ready).count();
            }
            posix_fadvise(bank.fd,base,width*record,POSIX_FADV_DONTNEED);
        }
        require(loaded==1500 && first(L)==loaded,"resident count");
        card.d.check_workers();
        std::fprintf(stderr,"BH global layers=40 experts=%d read_s=%.3f pack_write_s=%.3f write_s=%.3f\n",loaded,io,pack_write,write_seconds);
