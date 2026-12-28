// Receiver at the serializer pins. No access to internal audio, scheduler,
// or effect registers. SFX retirements and web voice tables are the oracle.
struct HdmiReceiver {
    using Bits=uint64_t;
    struct Voice {
        struct Sample { int16_t l,r; };
        std::vector<Sample> table;
        size_t pos;
    };
    Voice voices[8];
    int terc[1024];
    const unsigned profile;
    const unsigned inject;
    unsigned samples=0, checked=0, packets=0, audible=0, events=0;
    Bits cells[4]={}, reference[2]={};
    unsigned header=0;

    HdmiReceiver(unsigned mode,unsigned fault,bool loadVoices=true):profile(mode),inject(fault) {
        for (auto &code:terc) code=-1;
        const unsigned symbols[]={668,611,740,738,369,286,398,316,716,313,412,710,654,625,355,707};
        for (int i=0;i<16;++i) terc[symbols[i]]=i;
        if(!loadVoices) return; // Alternate cartridges supply their own PCM reference.
        std::FILE *f=std::fopen("build/voices.bin","rb");
        if (!f) fail("voice fixture");
        uint8_t entry[32];
        while(std::fread(entry,1,32,f)==32) {
            if(entry[0]>=8) fail("voice slot");
            Voice &voice=voices[entry[0]];
            if(voice.table.size()!=unsigned(entry[2]+256*entry[3])) fail("voice sample number");
            voice.table.push_back({int16_t(entry[28]+256*entry[29]),int16_t(entry[30]+256*entry[31])});
        }
        std::fclose(f);
        for(auto &voice:voices) {
            voice.pos=voice.table.size();
            if(!voice.pos) fail("empty voice");
        }
    }
    static unsigned flags(int value,unsigned n,unsigned channel) {
        const unsigned status=(n==2 || n==25 || n==33 || n==20+channel);
        return (status<<2) | ((__builtin_parity(uint16_t(value))^status)<<3);
    }
    // A new CPU event crosses the four-stage synchronizer in the time
    // the same raw pixel takes to reach the HDMI scheduler.
    void pixel(bool sfx, unsigned code, unsigned y, unsigned x, unsigned field) {
        if(sfx && code>=1 && code<=8) {
            voices[code-1].pos=0;
            events++;
        }
        if(x!=320 && (x!=920 || y%15)) return;
        int l=0,r=0;
        for(auto &voice:voices) {
            if(voice.pos<voice.table.size()) {
                const auto &sample=voice.table[voice.pos++];
                l+=sample.l;
                r+=sample.r;
            }
        }
        pcm(l,r,x,field);
    }
    void pcm(int l,int r,unsigned x,unsigned field) {
        if(field && (l||r)) ++audible;
        unsigned pos=samples++%192;
        const Bits control=flags(l,pos,0)|(flags(r,pos,1)<<4);
        reference[x==920]=(Bits(uint16_t(l))<<8)|(Bits(uint16_t(r))<<32)|(control<<48);
    }
    static Bits payload(Bits raw,unsigned count) {
        unsigned acc=0;
        for(unsigned k=0;k<count+8;k++) {
            const auto feedback=(acc>>7)^((raw>>k)&1);
            acc=((acc<<1)&255)^(feedback?193:0);
        }
        if(acc) fail("HDMI packet BCH",acc,0);
        return raw&((Bits(1)<<count)-1);
    }
    void finish(bool second,unsigned v,unsigned i) {
        const unsigned actual=payload(header,24);
        header=0;
        unsigned expected=0;
        Bits values[4]={};
        if(!second) {
            const unsigned n=i%15==0?2:1;
            expected=2|(((1u<<n)-1)<<8);
            for(unsigned j=0;j<n;j++) {
                if((samples-n+j)%192==0) expected|=1u<<(20+j);
                values[j]=reference[j];
            }
            // This negative control changes the PCM reference and leaves
            // the whole packet, including every parity bit, untouched.
            if(inject==2 && !packets) values[0]^=256;
            checked+=n;
        } else if(i%45==2) {
            expected=1;
            for(auto &x:values) x=0x0018000a220100ull;
        } else if(v==720) {
            expected=0x0d0282;
            values[0]=0x0408281229ull;
        } else if(v==721) {
            expected=0x0a0184;
            values[0]=0x170;
        }
        if(actual!=expected) fail("HDMI header",actual,expected);
        for(unsigned k=0;k<4;k++) {
            const Bits part=payload(cells[k],56);
            cells[k]=0;
            if(part!=values[k]) {
                if((part>>32)!=(values[k]>>32)) fail("HDMI audio or metadata high",part>>32,values[k]>>32);
                fail("HDMI audio or metadata low",part,values[k]);
            }
        }
        ++packets;
    }
    void blank(unsigned x,unsigned y,unsigned data,unsigned field) {
        const bool early=profile&8;
        const bool shift=(profile&4) && x>=1390;
        const unsigned v=shift ? y>=724&&y<729 : y>=725&&y<730;
        const unsigned sync=(x>=1390&&x<1430)|(v<<1);
        const unsigned i=field*750+(y+30)%750;
        const unsigned origin=early?1312:1440;
        const unsigned size=(profile&1)||i%45==2||y==720||y==721 ? 64 : 32;
        unsigned expected=(control[0]<<20)|(control[0]<<10)|control[sync];
        if(x>=origin && x<origin+size) {
            const unsigned j=x-origin, k=j&31;
            const int blue=terc[data&1023],green=terc[(data>>10)&1023],red=terc[data>>20];
            if(blue<0 || green<0 || red<0) fail("HDMI illegal TERC4");
            if((blue&11)!=int(sync+(j?8:0))) fail("HDMI sync or D3",blue,sync);
            header|=unsigned(blue>>2&1)<<k;
            for(unsigned r=0;r<4;r++)
                cells[r]|=Bits((green>>r&1)+2*(red>>r&1))<<(2*k);
            if(inject==1 && !packets && j==20) cells[0]^=Bits(1)<<40;
            if(k==31) finish(j>=32,y,i);
            return;
        } else if((x>=origin-2 && x<origin) || (x>=origin+size && x<origin+size+2)) {
            expected=(307<<20)|(307<<10)|(v?355:654);
        } else if(x>=origin-10 && x<origin-2) {
            expected=(control[1]<<20)|(control[1]<<10)|control[sync];
        } else if((y==749 || y<719) && x>=1640) {
            expected=x>=1648 ? (716<<20)|(307<<10)|716 :
                (control[0]<<20)|(control[1]<<10)|control[sync];
        }
        if(data!=expected) fail("HDMI control or guard",data,expected);
    }
    void summary(unsigned frames) {
        if(checked!=frames*800 || samples!=checked+800) fail("sample count",checked,frames*800);
        std::printf("PASS HDMI %u packets, %u stereo samples (%u nonzero), %u game effect%s\n",
                    packets,checked,audible,events,events==1?"":"s");
    }
};
