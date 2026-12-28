// Optional, in-memory NOR fixture for exactly one Beacon document save.
// The file store is never reachable during cartridge loading or gameplay.
struct DocumentFixture {
    static constexpr unsigned base=0x220000, body=base+4096, end=body+16384;
    bool active=false,cs=true,sck=false,enabled=false;
    unsigned bits=0,op=0,addr=0,byte=0,busy=0,sectors=0,programs=0,reads=0;
    std::array<uint8_t,end-base> cells;
    DocumentFixture(){cells.fill(255);}
    void edge(){
        if(cs && !t.flash_cs){
            if(t.flash_clk)fail("High SCK at file select");
            bits=addr=op=byte=0;
        }
        if(!t.flash_cs && t.flash_clk && !sck){
            byte=((byte<<1)|t.flash_mosi)&255;
            ++bits;
            if(bits==8){
                op=byte;
                if(busy && op!=5)fail("File command while busy",op);
            }else if(bits>8 && bits<=32)addr=(addr<<1)|t.flash_mosi;
            if(bits==32 && (op==2 || op==3 || op==32)){
                if(addr<base || addr>=end || addr%256)fail("File address",addr);
                if(op!=3 && !enabled)fail("File write without WREN");
            }
            if(op==2 && bits>32 && !(bits%8)){
                if(bits>2080)fail("Page wrap");
                cells.at(addr-base+(bits-40)/8)&=byte;
            }
        }
        if(!t.flash_cs && !t.flash_clk && sck){
            unsigned data=0;
            if(op==5)data=(enabled?2:0)|(busy?1:0);
            if(op==3 && bits>=32){
                auto p=addr+(bits-32)/8;
                if(p>end)fail("Read outside file bank",p);
                if(p<end)data=cells.at(p-base);
            }
            t.flash_miso=(data>>(7-bits%8))&1;
        }
        if(!cs && t.flash_cs){
            if(t.flash_clk || bits%8)fail("File framing");
            switch(op){
            case 0x35:
                if(bits!=16)fail("Protection check");
                break;
            case 5:
                if(bits!=16)fail("Status check");
                if(busy)--busy;
                break;
            case 6:
                if(bits!=8 || enabled)fail("Bad WREN");
                enabled=true;
                break;
            case 0x20:
                if(bits!=32 || sectors>=5 || addr!=base+4096*sectors++)fail("File erase",addr);
                std::fill_n(cells.begin()+(addr-base),4096,255);
                enabled=false;busy=3;
                break;
            case 2:
                if(sectors!=5 || programs>64)fail("Unexpected page");
                if(programs<64){
                    if(bits!=2080 || addr!=body+256*programs)fail("Document page",addr);
                }else if(bits!=160 || addr!=base || reads!=1)fail("Premature commit");
                ++programs;enabled=false;busy=2;
                break;
            case 3:
                if(!reads){
                    if(programs!=64 || addr!=body || bits!=32+8*16384)fail("Document readback");
                }else if(reads!=1 || programs!=65 || addr!=base || bits!=160)fail("Header readback");
                ++reads;
                break;
            default:fail("Unexpected command in file test",op);
            }
        }
        cs=t.flash_cs;sck=t.flash_clk;
    }
    unsigned word(unsigned offset)const{
        unsigned v=0;
        for(int k=0;k<4;k++)v=(v<<8)|cells.at(offset+k);
        return v;
    }
    void verify(unsigned length){
        if(reads!=2 || enabled || busy || !cs)fail("Unfinished save");
        unsigned crc=~0u;
        for(unsigned i=4096;i<cells.size();++i){
            crc^=unsigned(cells[i])<<24;
            for(int k=0;k<8;k++)crc=(crc<<1)^((crc>>31)?0x04c11db7:0);
        }
        if(word(0)!=0x42434612 || word(4)!=0xfffe0001 || word(8)!=crc || word(12)!=~crc)
            fail("Saved document header",word(8),crc);
        auto data=[&](unsigned k){return (word(4096+4*(k/2))>>((k%2)*16))&65535;};
        if(data(0)!=length+1 || data(32+length)!=0)fail("Saved text length",data(0),length+1);
        for(unsigned i=0;i<6;i++)if(data(i+1)!=unsigned("Sum.gl"[i]))fail("Saved name");
        for(unsigned i=33+length;i<8192;i++)if(data(i))fail("File tail not clear");
        active=false;
        printf("PASS simulated flash save after D16, %u sectors, %u programs, CRC %08x\n",sectors,programs,crc);
    }
};
