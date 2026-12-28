// Drive the real board design with an SDR chip, serial line and ER1
// payloads. The oracle observes the four ten-bit serializer inputs.
#include "Vscanout.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

static unsigned frame,column,line,step;
[[noreturn]] static void fail(const char *what, unsigned got=0, unsigned want=0){
    std::fprintf(stderr,"Beacon frame %u, pixel (%u,%u), scene %u: %s (got %x expected %x)\n",
        frame,column,line,step,what,got,want);
    std::exit(1);
}
#include "tmds_receiver.hpp"
#include "hdmi_receiver.hpp"

#ifdef STATION
// An independent, read-only SPI peripheral. The separate RTL NOR bench
// covers writes. This replay must never enable writes or send a USB mount.
struct Resident {
    std::vector<uint8_t> disc=std::vector<uint8_t>(0x61000);
    unsigned bits=0,command=0,transactions=0;
    bool clk=false,cs=true,done=false;
    Resident(){
        auto *f=std::fopen("build/link-station.bin","rb");
        if(!f || std::fread(disc.data(),1,disc.size(),f)!=disc.size())fail("missing SPI fixture");
        std::fclose(f);
    }
    void edge(Vscanout &t){
        if(t.change)fail("unexpected ER1 traffic during local replay");
        if(!t.nor_cs && cs){
            if(t.nor_clk)fail("SPI select with clock high");
            command=bits=0;
        }
        if(!t.nor_cs && t.nor_clk && !clk){
            if(bits<32)command=(command<<1)|t.nor_out;
            ++bits;
            if(bits==8 && command!=(transactions?3u:0x9fu))fail("unexpected SPI operation",command);
        }
        if(!t.nor_cs && !t.nor_clk && clk){
            if(!transactions && bits>=8 && bits<32)
                t.nor_in=(0x0b4017u>>(31-bits))&1;
            else if(transactions==1 && bits>=32 && (bits-32)/8<disc.size())
                t.nor_in=(disc[(bits-32)/8]>>(7-bits%8))&1;
            else t.nor_in=1;
        }
        if(t.nor_cs && !cs){
            if(!transactions){
                if(bits!=32)fail("JEDEC length",bits,32);
                if(t.pass!=3 || t.reads<2097152 || t.writes<4194304)fail("skipped SDRAM test");
            }else if(transactions==1){
                if(command!=0x03100000 || bits!=32+8*0x60008)fail("wrong system read",command);
            }else if(transactions<20){
                const unsigned want=0x03200000+((transactions-2)<<15);
                if(command!=want || bits!=160)fail("wrong file header",command,want);
            }else fail("unexpected extra SPI transaction");
            ++transactions;
        }
        if(t.mounted && !done){
            if(transactions!=20 || !t.nor_cs)fail("premature disc mount",transactions,20);
            std::printf("PASS frame %u full RAM sweep, SPI system disc and 18 local headers without ER1\n",frame);
            done=true;
        }
        clk=t.nor_clk;cs=t.nor_cs;
    }
};
#else
struct Sector { uint32_t number,words[16]; };
struct Mount {
    std::vector<Sector> blocks;
    size_t current=0;
    unsigned wait=0,startFrame=0;
    bool waiting=false,clock=false,done=false;
    Mount(){
        std::FILE *f=std::fopen("build/link-disc.bin","rb");
        if(!f)fail("no mount fixture");
        Sector s;
        while(std::fread(&s,sizeof(s),1,f)==1)blocks.push_back(s);
        std::fclose(f);
        if(blocks.size()<1000)fail("short mount");
    }
    void send(Vscanout &t,unsigned cmd,unsigned arg,unsigned tag){
        t.packet[17]=cmd;
        t.packet[16]=arg<<16|tag;
        t.change=!t.change;
    }
    void poll(Vscanout &t){
        if(done||!t.ready)return;
        if(wait){--wait;return;}
        if(!startFrame){
            if(t.pass!=3 || t.reads<2097152 || t.writes<4194304)fail("skipped SDRAM test");
            startFrame=frame;
            std::printf("PASS full RAM startup at frame %u\n",frame);
            std::fflush(stdout);
        }
        const unsigned sequence=t.reply[17]&65535;
        if(waiting){
            if(sequence==current)return;
            if(sequence!=current+1 || t.reply[17]>>16!=blocks[current].number)
                fail("wrong mount sector",sequence,current+1);
            for(int j=0;j<16;j++)if(t.reply[j]!=blocks[current].words[j])
                fail("bad SDRAM readback",t.reply[j],blocks[current].words[j]);
            waiting=false;
            ++current;
        }
        if(current<blocks.size()){
            const auto &s=blocks[current];
            for(int j=0;j<16;j++)t.packet[j]=s.words[j];
            send(t,0xb100,s.number,current);
            waiting=true;
        }else if(!clock){
            send(t,0xb201,0x111c,0);
            clock=true;wait=32;
        }else{
            send(t,0xb200,0,0xbec2);
            done=true;
            std::printf("PASS %zu sectors written and read through the mount window\n",current);
            std::fflush(stdout);
        }
    }
};

#endif
struct Actions {
    static constexpr size_t area=1280*720;
    std::array<uint32_t,area> pixels;
    std::vector<uint32_t> reference=std::vector<uint32_t>(area);
    std::FILE *plan;
    std::string scene;
    std::vector<uint8_t> data;
    unsigned offset=0,accepted=0,deadline=0,complete=0;
    Actions(){
        plan=std::fopen("build/link-plan.txt","r");
        if(!plan)fail("no event script");
        next();
    }
    void next(){
        char name[48],hex[256];
        unsigned reports;
        if(std::fscanf(plan,"%47s %u %255s",name,&reports,hex)!=3){
            complete=frame+14;
            return;
        }
        if(offset!=data.size()*2340)fail("event sent too late");
        deadline=frame+80;
        scene=name;
        auto path="build/link-"+scene+".rgba";
        std::FILE *f=std::fopen(path.c_str(),"rb");
        if(!f||std::fread(reference.data(),4,area,f)!=area)fail("missing pixel fixture");
        std::fclose(f);
        accepted+=reports;
        offset=0;
        data.clear();
        if(reports)for(size_t k=0;k<std::strlen(hex);k+=2){
            unsigned v;
            if(std::sscanf(hex+k,"%2x",&v)!=1)fail("bad UART vector");
            data.push_back(v);
        }
    }
    void tick(Vscanout &t){
        t.rx=1;
        if(offset>=data.size()*2340)return;
        const unsigned bit=offset/234%10;
        const uint8_t c=data[offset/2340];
        t.rx=bit==0?0:bit==9?1:(c>>(bit-1))&1;
        ++offset;
    }
    void finish(Vscanout &t){
        if(complete||!t.mounted)return;
        if(!step&&deadline==80)deadline=frame+80;
        const auto n=area*4;
        if(t.good==accepted&&!std::memcmp(reference.data(),pixels.data(),n)){
            std::printf("PASS frame %u %-10s all 921600 HDMI pixels, mode %u\n",frame,scene.c_str(),t.mode);
            std::fflush(stdout);
            ++step;next();
        }else if(frame==deadline){
            if(auto *f=std::fopen("build/beacon-mismatch.rgba","wb")){
                std::fwrite(pixels.data(),4,area,f);std::fclose(f);
            }
            std::fprintf(stderr,"%s, accepted %u expected %u, mode %u\n",scene.c_str(),t.good,accepted,t.mode);
            for(unsigned i=0;i<area;i++)if(pixels[i]!=reference[i]){
                std::fprintf(stderr,"First difference (%u,%u)\n",i%1280,i/1280);
                fail("pixel mismatch",pixels[i],reference[i]);
            }
            fail("missed UART action",t.good,accepted);
        }
    }
};
static Actions *actions;
int main(){
    prepare();
#ifdef STATION
    Resident disc;
#else
    Mount mount;
#endif
    actions=new Actions();
    HdmiReceiver receiver(14,0);
    VerilatedContext context;context.threads(1);
    Vscanout t(&context);
#ifdef STATION
    t.nor_in=1;
#endif
    t.sys=t.clk=t.lock=t.change=0;t.rx=1;
    for(int i=0;i<18;i++)t.packet[i]=0;
    t.eval();
    for(int n=0;n<12;n++){
        t.sys=t.clk=1;t.eval();t.sys=t.clk=0;t.eval();
    }
    t.lock=1;
    for(int n=0;n<4;n++){t.clk=1;t.eval();t.clk=0;t.eval();}
    if(t.reset)fail("reset release");
    unsigned previous=0,scans=0,swaps=0;
    uint64_t visible=0;
    int r=4,g=4,b=4;
    constexpr unsigned w=1650,h=750,latency=7;
    for(frame=0;frame<360;++frame){
        const bool drain=actions->complete&&frame==actions->complete;
        unsigned hash=0;
        for(unsigned k=0;k<(drain?latency:w*h);++k){
            column=k%w;line=(720+k/w)%h;
            if(t.col!=column||t.row!=line)fail("raster");
            t.clk=1;t.sys=0;t.eval();
            if(t.failed||t.video_fault||t.bad)fail("SDRAM, VDP, or UART error",t.bad);
            if(k==0&&frame>1&&t.digest!=previous)fail("scan digest",previous,t.digest);
            if(frame>1||(frame==1&&k>=latency)){
                const unsigned x=(column+w-latency)%w;
                const unsigned y=column<latency?(line+h-1)%h:line;
                if(x<1280&&y<720){
                    const unsigned red=decode(t.symbols>>20,r);
                    const unsigned green=decode((t.symbols>>10)&1023,g);
                    const unsigned blue=decode(t.symbols&1023,b);
                    const unsigned rgb=red<<16|green<<8|blue;
                    hash=(hash<<1)^(hash>>31?0x04c11db7u:0)^rgb;
                    actions->pixels[1280*y+x]=0xff000000u|(blue<<16)|(green<<8)|red;
                    if(!t.mounted&&!t.ready&&t.pass!=3&&rgb!=0x19223b)fail("startup backdrop");
                    ++visible;
                }else{
                    receiver.blank(x,y,t.symbols,frame-(column<latency));
                    r=g=b=4;
                }
            }
            const bool rising=(0x129>>(k%11))&1;
            if(rising){
#ifndef STATION
                if(!mount.done)mount.poll(t);
                else if(t.mounted&&frame%30==0&&!k&&t.ready)mount.send(t,0xb201,0x111c,0);
#endif
                if(t.mounted)actions->tick(t);
                if(t.swap)++swaps;
            }
            receiver.pixel(rising&&t.fire,t.a,line,column,frame);
            t.clk=0;t.sys=rising;t.eval();
#ifdef STATION
            if(rising)disc.edge(t);
#endif
        }
        if(drain){
#ifdef STATION
            if(!disc.done)fail("standalone boot was not observed");
#endif
            receiver.summary(scans);
            if(visible!=921600ull*scans||receiver.events!=1||!receiver.audible||
                step!=13||t.good!=actions->accepted||t.mode!=0||!t.mounted)
                fail("incomplete board replay",step,13);
            std::printf("PASS Beacon HDMI, %u scans, %llu pixels, %u swaps, %u UART reports, %u refreshes\n",
                scans,(unsigned long long)visible,swaps,t.good,t.refreshes);
            t.final();
            delete actions;
            return 0;
        }
        if(frame){
            previous=hash;
            ++scans;
            actions->finish(t);
        }
        if(frame%30==29){
            std::printf("Frame %u, memory pass %u, SDR reads %u, writes %u\n",frame,t.pass,t.reads,t.writes);
            std::fflush(stdout);
        }
    }
    fail("timed out waiting for requested scenes");
}
