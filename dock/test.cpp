// Execute a complete launch and return using only UART reports. Independent
// NOR, SDR and HDMI receivers observe edges outside the design.
#include "Vscanout.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <string>
#include <vector>
#include <cstdlib>

static Vscanout t;
static uint64_t cycles=0, next_o=11, next_p=4;
static unsigned fields=0, scanned=0, audible=0;
static bool fault=false;
[[noreturn]] static void fail(const char* why,unsigned got=0,unsigned want=0) {
    std::fprintf(stderr,"At %llu, scan %u (%d,%d) pc %04x os %d game %d tick %d status %08x: %s (%08x != %08x)\n",
        (unsigned long long)cycles,fields,t.col,t.row,t.pc,t.state,t.game_state,t.ticks,t.front,why,got,want);
    std::exit(1);
}
#include "../tests/tmds_receiver.hpp"
#include "../tests/hdmi_receiver.hpp"
static HdmiReceiver link_rx(14,0);
static std::string path="build/dock/";
static std::vector<uint8_t> read_file(const std::string& name) {
    std::ifstream file(path+name,std::ios::binary);
    if(!file)fail(("Missing "+name).c_str());
    return {std::istreambuf_iterator<char>(file),{}};
}
#include "document.hpp"
static DocumentFixture doc;
struct Nor {
    bool clk=false,cs=true;
    unsigned command=0,bits=0,transactions=0,games=0;
    std::vector<uint8_t> sys,cart;
    void edge() {
        if(doc.active){doc.edge();return;}
        if(cs && !t.flash_cs){
            if(t.flash_clk)fail("SCK high at select");
            command=bits=0;
        }
        if(!t.flash_cs && t.flash_clk && !clk){
            if(bits<32)command=command*2+t.flash_mosi;
            if(++bits==8 && command!=(transactions?3u:0x9fu))fail("NOR write or bad SPI opcode",command);
        }
        if(!t.flash_cs && !t.flash_clk && clk){
            t.flash_miso=1;
            if(!transactions && bits>=8 && bits<32)t.flash_miso=(0x0b4017u>>(31-bits))&1;
            else if(transactions && bits>=32){
                auto addr=(command&0xffffff)+(bits-32)/8;
                if(addr>=0x290000 && addr<0x290000+sys.size())
                    t.flash_miso=(sys[addr-0x290000]>>(7-bits%8))&1;
                else if(addr>=0x300000 && addr<0x300000+cart.size())
                    t.flash_miso=(cart[addr-0x300000]>>(7-bits%8))&1;
                else if(addr<0x200000 || addr>=0x290000)fail("Read outside NOR images",addr);
            }
        }
        if(!cs && t.flash_cs){
            if(t.flash_clk || bits%8)fail("Truncated NOR read",bits);
            if(!transactions){
                if(t.pass!=3 || t.reads<2097152 || t.writes<4194304 || bits!=32)fail("Incomplete SDR test");
            }else if(transactions==1){
                if(command!=0x03290000 || bits!=32+8*0x60008)fail("System disc range",command);
            }else if(transactions<20){
                auto expect=0x03200000+((transactions-2)<<15);
                if(command!=expect || bits!=160)fail("Document header",command,expect);
            }else{
                if(command!=0x03300000 || bits/8+4096<cart.size() || bits/8>cart.size()+4)
                    fail("Cartridge stream size",bits/8,cart.size());
                ++games;
            }
            ++transactions;
        }
        clk=t.flash_clk;cs=t.flash_cs;
    }
};
static Nor nor;
static int red=4,green=4,blue=4,held=0;
static std::vector<uint8_t> pixels, oracle;
static unsigned matched=0, scan_hash=0, last_scan=0;
static void hdmi() {
    unsigned h=t.col,v=t.row;
    if(!h&&v==720)++fields;
    auto f=fields-1;
    if(h==320 || (h==920 && v%15==0)){
        if(t.playing){
            int value=t.quiet?0:held;
            link_rx.pcm(value,value,h,f);
            if(value)++audible;
        }else{
            // Use the web synthesizer's independent 48 kHz voice tables.
            link_rx.pixel(false,0,v,h,f);
            if(t.quiet){
                --link_rx.samples;
                link_rx.pcm(0,0,h,f);
            }
        }
    }
    if(f<1 || (f==1&&v==720&&h<8))return;
    unsigned x=(h+1650-8)%1650,y=h<8?(v+749)%750:v;
    if(x<1280&&y<720){
        unsigned rgb=decode(t.symbols>>20,red)<<16|decode((t.symbols>>10)&1023,green)<<8|
                     decode(t.symbols&1023,blue);
        // Digest all active pixels decoded from the TMDS symbols,
        // independently of the analyser on the unencoded RGB side.
        scan_hash=(scan_hash<<1)^((scan_hash>>31)?0x04c11db7u:0u)^rgb;
        if(x==1279 && y==719){last_scan=scan_hash;scan_hash=0;}
        unsigned k=(x+y*1280)*4;
        pixels[k]=rgb>>16; pixels[k+1]=rgb>>8; pixels[k+2]=rgb; pixels[k+3]=255;
        if(!oracle.empty()){
            unsigned at=((x>>2)+(y>>2)*320)*4;
            unsigned expected=(oracle.at(at)<<16)|(oracle.at(at+1)<<8)|oracle.at(at+2);
            if(rgb!=expected)fail("D16 decoded pixel",rgb,expected);
            ++matched;
        }
    }else{
        link_rx.blank(x,y,t.symbols,f-(h<8&&v==720));
        red=green=blue=4;
    }
    if(x==1649&&y==719)++scanned;
}
static void edge(){
    auto stamp=std::min(next_o,next_p);
    bool vo=next_p==stamp,so=next_o==stamp;
    if(vo){
        if(!t.clk&&!t.reset)hdmi();
        t.clk=!t.clk;next_p+=4;
    }
    if(so){
        if(!t.osc){
            // Capture the mixer on its valid edge, before the CDC bridge.
            if(t.quiet || !t.playing)held=0;
            else if(t.sample_valid)held=t.pcm&0xfffe;
            if(!t.playing && !t.quiet && t.sample_valid && t.pcm)
                link_rx.pixel(true,t.pcm>>1,0,0,fields);
        }
        t.osc=!t.osc;next_o+=11;
        if(t.osc)++cycles;
    }
    t.eval();
    if(so&&t.osc){
        nor.edge();
        if(!t.boot && t.trouble)fail("Hardware deadline or memory test failed");
        if(!(cycles%27000000))
            printf("  %3llu s, scan %4u, state %d, status %08x, field %08x\n",
                (unsigned long long)(cycles/27000000),fields,t.state,t.front,t.field);
    }
}
static void run(unsigned n){auto end=cycles+n;while(cycles<end)edge();}
template<class F> void until(F ok,const char *why,unsigned limit=10000000){
    auto end=cycles+limit;
    while(!ok()){
        if(cycles>end)fail(why);
        edge();
    }
}
static unsigned local_word(unsigned index) {t.peek=index;t.eval();return t.local_word;}
static unsigned peek(unsigned byte) {t.address=byte/4;t.eval();return t.memory;}
static void send_byte(uint8_t b){
    t.rx=0;run(234);
    for(int i=0;i<8;i++){t.rx=(b>>i)&1;run(234);}
    t.rx=1;run(234);
}
static void send(std::array<uint8_t,7> body){
    unsigned old=t.good;
    for(int i=0;i<6;i++){
        body[6]^=body[i];
        for(int k=0;k<8;k++)body[6]=(body[6]<<1)^((body[6]&128)?7:0);
    }
    send_byte(0xc0);
    for(auto b:body){
        if(b==0xc0 || b==0xdb){send_byte(0xdb);send_byte(b==0xc0?0xdc:0xdd);}
        else send_byte(b);
    }
    send_byte(0xc0);
    if(t.bad || t.good!=old+1)fail("UART acceptance",t.good,old+1);
}
static void key(unsigned code){send({0x7f,0,0,uint8_t(code),255,255,0});}
static void click(unsigned x,unsigned y) {
    for(uint8_t b:{128,0})send({uint8_t(0x60+(y>>5)),b,0,0,uint8_t(x),uint8_t(y*8+(x>>8)),0});
}
struct Step{unsigned key,warp,cmd,hash;int turn;};
static void play(Step s){
    send({0xd6,uint8_t(s.key),uint8_t(s.key>>8),uint8_t(s.turn),uint8_t(s.warp),uint8_t(s.cmd),0});
}
static void dump(const char* name){
    std::ofstream f(path+name+".rgba",std::ios::binary);
    f.write((char*)pixels.data(),pixels.size());
}
int main(int argc,char **argv){
    Verilated::commandArgs(argc,argv);
    setbuf(stdout,nullptr);
    prepare();
    fault=argc>1 && std::string(argv[1])=="fault";
    bool save_test=argc>1 && std::string(argv[1])=="save";
    bool buttons=argc>1 && std::string(argv[1])=="buttons";
    unsigned route=0;
    if(argc>1 && std::string(argv[1])=="route"){
        route=argc>2?std::atoi(argv[2]):0;
        if(!route||route>11088)fail("Specify a route length from 1 to 11088");
    }
    bool rebuild=argc>1 && std::string(argv[1])=="rebuild";
    bool twice=rebuild || (argc>1 && std::string(argv[1])=="twice");
    nor.sys=read_file("system.bin");nor.cart=read_file("cart.bin");
    if(fault)nor.cart.at(8192+23)^=1;
    pixels.resize(1280*720*4);
    unsigned desk,dirty,length,reboot,result,n;
    std::ifstream fixtures(path+"test.txt");
    if(!(fixtures>>desk>>dirty>>length>>reboot>>result>>n) || n!=11)fail("Missing vectors");
    std::vector<Step> steps(n);
    for(auto &s:steps)if(!(fixtures>>s.key>>s.turn>>s.warp>>s.cmd>>s.hash))fail("Missing game step");
    t.rx=1;t.flash_miso=1;t.boot=1;t.reset=1;
    run(12);t.boot=0;t.reset=0;
    until([]{return t.artwork&&t.ready&&!t.mode&&t.ticks>=2;}, "Desktop boot timeout",70000000);
    run(450000*4);
    dump("actual");
    auto want=read_file("desktop.rgba");
    if(want!=pixels){
        unsigned bad=0;
        for(size_t i=0;i<want.size();i+=4)for(int j=0;j<4;j++)if(want[i+j]!=pixels[i+j]){
            if(++bad<5)printf("  pixel %zu,%zu, channel %d got %02x expected %02x\n",
                (i/4)%1280,(i/4)/1280,j,pixels[i+j],want[i+j]);
            break;
        }
        fail("Lighthouse pixels",bad);
    }
    if(t.field!=desk || nor.transactions!=20 || t.heartbeat!=0xbe)fail("Desktop check",t.field,desk);
    printf("PASS 8 MiB SDRAM, real SPI boot, lighthouse %08x. No PC service.\n",t.field);
    click(120,175);run(450000*4);
    key(12);
    until([]{return t.mode==1;},"Expected Forge");
    until([]{return t.mode==2;},"Expected program",25000000);
    until([&]{return t.mode==0 && t.ready && local_word(result)==2026;},"Expected 02026");
    run(450000*3);
    auto compiled=peek(0x500000);
    printf("PASS Sum.gl + F5 -> 02026, code %08x\n",compiled);
    // Bring Editor to front, change the live buffer and leave the undo
    // journal and a dirty document in RAM. Never save to the NOR fixture.
    click(206,674);run(450000*3);
    auto previous=local_word(length);
    key('X');run(450000*4);
    if(!local_word(dirty)||local_word(length)!=previous+1)fail("Pending edit",local_word(length),previous+1);
    key(16);run(450000*4); // Ctrl+A
    key(24);run(450000*5); // Ctrl+X
    if(t.slot||!t.ready||local_word(length))fail("Ctrl+X did not cut selection");
    key(26);run(450000*5);
    if(local_word(length)!=previous+1)fail("Undo cut");
    printf("PASS Ctrl+X cuts text and undo restores it\n");
    for(unsigned pass=0;pass<1u+twice;pass++){
        if(!pass)click(1110,673);
        else key(30);
        until([]{return t.state==9;},"Expected D16 selection");
        until([]{return t.reading || ((t.front>>19)&15)==11;},"Expected load or RAM reuse");
        if(bool(t.reading)==bool(pass))fail("Wrong launch path");
        auto launch=cycles;
        if(t.heartbeat!=0xc4 || local_word(reboot)!=4)fail("Missing loading state");
        std::vector<uint32_t> protected_ram;
        for(unsigned i=0;i<0x100000;i+=4)protected_ram.push_back(peek(i));
        for(unsigned i=0x500000;i<0x540000;i+=4)protected_ram.push_back(peek(i));
        until([]{return t.playing||t.damaged;},"Cartridge load timeout",pass?2000000:190000000);
        run(1);
        printf("PASS %s cartridge in %.3f s. ",pass?"cached":"streamed",(cycles-launch)/27000000.0);
        if(nor.games!=1)fail("NOR cartridge read count",nor.games);
        if(fault){
            if(!t.damaged||t.playing)fail("Corrupt cartridge accepted");
            printf("CRC rejected a flipped bit.\n");
        }else if(route){
            if(!t.playing || t.damaged || t.heartbeat!=0xd6)fail("Missing game heartbeat");
            std::ifstream recording(path+"screens.txt");
            printf("Following %u recorded inputs.\n",route);
            auto expect=steps.front().hash;
            unsigned previous=0, expected_scan=0;
            for(unsigned i=0;i<=route+1;++i){
                // An accepted key is latched at the next SHOW and is
                // visible one game frame later. Always start with neutral.
                // One neutral step drains the final complete picture before F12.
                Step next={0,0,unsigned(i==route+1?5:0),0,0};
                unsigned screen=0,level=0;
                if(i<route && !(recording>>next.key>>next.turn>>next.hash>>screen>>level))
                    fail("Missing route frame");
                play(next);
                until([&]{return t.ticks>i;},"Route frame timeout",6000000);
                if(t.ticks!=i+1||t.bad||t.good!=i+1)fail("Route report",t.good,i+1);
                if(i<=route && t.signature!=expect)fail("Recorded frame signature",t.signature,expect);
                if(i>=2 && last_scan!=expected_scan)fail("Decoded 720p frame",last_scan,expected_scan);
                if(i>=2 && t.field!=expected_scan)fail("720p analyser",t.field,expected_scan);
                if(i>=2 && (!((i-1)%100)||i-1==route))
                    printf("  route %u/%u     720p %08x\n",i-1,route,expected_scan);
                expect=next.hash;
                expected_scan=previous;
                previous=screen;
            }
            until([]{return !t.playing;},"F12 ignored after route");
            if(route>20 && audible<100)fail("Missing effects during route");
            printf("PASS %u game and 720p frames, F12 and %u nonzero PCM pairs\n",route,audible);
        }else{
            if(!t.playing || t.damaged || t.heartbeat!=0xd6)fail("Cartridge not running");
            printf("Running D16\n");
            for(unsigned j=0;j<n;j++){
                if(j+1<n)play(steps.at(j+1));
                until([&]{return t.ticks>j;},"D16 frame timeout",6000000);
                if(t.signature!=steps[j].hash)fail("Frame signature",t.signature,steps[j].hash);
                auto stem="f"+std::to_string(j);
                auto ram=read_file(stem+".ram");
                for(int k=0;k<4096;k++){
                    unsigned v=ram.at(k*2)+256*ram.at(k*2+1);
                    if(local_word(k)!=v)fail(("D16 RAM "+std::to_string(k)).c_str(),t.local_word,v);
                }
                if(j && matched<1280*720)fail("No D16 scanout",matched);
                matched=0;
                oracle=read_file(stem+".rgba");
                printf("  frame %2d  %08x  RAM OK  audible PCM %u\n",t.ticks,t.signature,audible);
            }
            if(t.reused<1000 || t.fetched<1000)fail("No texture traffic",t.reused,t.fetched);
            printf("PASS %u texture words reused, %u SDRAM reads in %u frames\n",t.reused,t.fetched,n);
            until([]{return matched>=1280*720;},"Menu scanout timeout");
            dump("menu");
            oracle.clear();
            if(audible<100)fail("Missing D16 sound",audible);
            if(pass==1) {
                uint32_t blue=0;
                for(unsigned k=0;k<1280*720;++k)
                    blue=(blue<<1)^((blue>>31)?0x04c11db7u:0)^0x275cc4u;
                const auto menu=t.field;
                auto change_screen=[](bool solid){
                    t.command=solid ? 0x5c01 : 0x5c00;
                    t.strobe=1;run(1);
                    t.strobe=0;t.command=0;run(450000*3);
                };
                change_screen(true);
                if(t.field!=blue)fail("Blue screen test",t.field,blue);
                change_screen(false);
                if(!t.playing||t.field!=menu)fail("Return from screen test",t.field,menu);
                printf("PASS isolated the video pixels and restored the game without resetting\n");
            }
            if(buttons){
                // The last vector highlights Back to Beacon. Fire and
                // Use both select that item, so first resume actual play.
                play({4096,0,0,0,0});
                run(450000*8);
                play({0,0,0,0,0});
                run(450000*6);
                if(!t.playing||t.signature==steps.back().hash)fail("Menu still active");
                t.buttons=3;run(450000*25);
                t.buttons=0;run(450000*3);
                if(!t.playing)fail("Short button overlap exited the game");
                t.buttons=3;run(450000*60);
                if(!t.playing)fail("Both buttons exited too early");
                until([]{return !t.playing;},"Both buttons did not return with UART disconnected");
                t.buttons=0;
            }else{
                play(pass ? Step{0,0,5,0,0} : Step{128,0,0,0,0});
                until([]{return !t.playing;},"Return command ignored");
            }
            printf("PASS game pixels and RAM, firing, turning, save, map, restore, pause and %s\n",
                buttons?"both board buttons":pass?"F12":"menu exit");
        }
        unsigned index=0;
        auto check_addr=[&](unsigned at){
            auto expected=protected_ram.at(index++);
            if(peek(at)!=expected)fail(("Damaged desktop at "+std::to_string(at)).c_str(),t.memory,expected);
        };
        for(unsigned i=0;i<0x100000;i+=4)check_addr(i);
        for(unsigned i=0x500000;i<0x540000;i+=4)check_addr(i);
        until([]{return !t.slot && t.ready && t.ticks>=3;},"Beacon did not resume");
        if(!local_word(dirty)||local_word(length)!=previous+1||t.heartbeat!=0xbe)
            fail("Lost the unsaved editor buffer");
        if(peek(0x500000)!=compiled)fail("Lost compiled program");
        printf("PASS 1.25 MiB protected, Beacon resumed with dirty edit and compiled image\n");
    }
    if(save_test){
        doc.active=true;
        key(19);
        until([]{return doc.reads==2;},"No document commit");
        until([&]{return !local_word(dirty);},"Document still dirty");
        doc.verify(previous+1);
        for(unsigned k=0;k<33+previous+1;++k){
            unsigned v=doc.word(4096+4*(k/2));
            unsigned resident=peek(0x44000+4*(k/2));
            if(((v^resident)>>((k%2)*16))&65535)fail("Saved file differs from RAM",k);
        }
        run(450000*3);
    }
    key(26);run(450000*4);
    if(local_word(length)!=previous)fail("Undo after D16");
    click(460,672);
    until([]{return t.mode==3&&t.ready&&t.ticks>=2;},"Sundiver failed after D16");
    run(450000*2);
    dump("vesper");
    auto before=link_rx.audible;
    send({0x7f,0,4,0,255,255,0}); // Space
    until([]{return link_rx.events>0;},"Missing Sundiver sound event");
    send({0x7f,0,0,0,255,255,0});
    run(450000*4);
    if(link_rx.audible-before<1000)fail("Missing Sundiver audio");
    printf("PASS Vesper effects after D16, %u nonzero stereo pairs\n",link_rx.audible-before);
    key(31);
    until([]{return !t.mode&&t.ready&&t.ticks>=2;},"Sundiver did not return");
    dump("resumed");
    if(rebuild){
        // A program launch clears the upper heap. Reusing a stale game
        // image here would allow a corrupted program to execute.
        key(12);
        until([]{return t.mode==1;},"No compiler after game");
        until([]{return t.mode==2;},"No guest after game",25000000);
        until([&]{return t.mode==0 && t.ready && local_word(result)==2026;},"Second build failed");
        run(450000*3);
        key(30);
        until([]{return t.reading;},"Forge failed to invalidate cached cartridge");
        until([]{return t.playing && t.ticks;},"Reload failed",190000000);
        if(t.signature!=steps.front().hash||nor.games!=2)fail("Stale RAM after Forge");
        play({0,0,5,0,0});
        until([]{return !t.slot && t.ready && t.ticks>=3;},"Final desktop return failed");
        printf("PASS recompiled Sum.gl, reloaded cartridge from flash and returned\n");
    }
    printf("PASS editor undo and Sundiver round trip. %u full HDMI scans, %u stereo samples, %u SPI transactions.\n",
         scanned,link_rx.checked,nor.transactions);
    if(link_rx.checked<scanned*800 || nor.transactions!=21u+rebuild)fail("Incomplete end-to-end run");
    return 0;
}
