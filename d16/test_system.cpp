#include "Vscanout.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

// The next input report goes out while the previous frame renders. Sample
// the instruction stream on retirement and read the complete CPU RAM on swap.
struct Frame {
    uint32_t key,turn,warp,command,signature,count,trace;
    uint16_t ram[4096];
    uint32_t image[320*180];
};
static Vscanout uut;
// Ring slots hold the displayed frame, the pending swap and the report
// going out over the serial wire. Long runs use constant memory.
static std::array<Frame,3> frames;
static uint64_t next_o=11,next_p=4,cycles=0;
static uint32_t hash=0,instructions=0,pixels=0,bad_pixels=0,sounds=0,audio=0;
static int index_now=-1;
static unsigned fields=0;
[[noreturn]] static void fail(const char *why,unsigned got=0,unsigned want=0){
    std::fprintf(stderr,"HDMI scan %u at (%u,%u), cycle %llu. %s (got %x expected %x)\n",
        fields,uut.col,uut.row,(unsigned long long)cycles,why,got,want);
    std::exit(1);
}
#include "../tests/tmds_receiver.hpp"
#include "../tests/hdmi_receiver.hpp"
static HdmiReceiver *receiver=nullptr;
static int red=4,green=4,blue=4,held=0;
static unsigned long long decoded=0;
static unsigned scanned=0;
static std::vector<uint8_t> media;
struct Sample { unsigned start=0,left=0; int pending=-1; };
static Sample voices[4];
static unsigned mixed=0,overlaps=0;
// The 11,025 Hz mixer services voices sequentially. An SFX arriving after
// its voice was visited belongs to the NEXT sample. Derive the deadlines
// from the frequencies, using only bus acknowledgements to track latency.
static uint64_t first_visit(unsigned n){
    return (uint64_t(n)*27000000+11024)/11025+1;
}
static void sound_clock(){
    if(!uut.running)return;
    static uint64_t now=0,visit=first_visit(1);
    static unsigned slot=0,reads[3],cursor=0,end=0;
    static int sum=0;
    if(bool(uut.audio_req)!=(cursor<end))fail("Unexpected PCM memory request");
    if(cursor<end){
        if(uut.audio_address!=reads[cursor])fail("PCM read address",uut.audio_address,reads[cursor]);
        if(uut.audio_ack && ++cursor==end)visit=now+2;
    }else if(uut.audio_ack)fail("Unexpected PCM memory response");
    if(bool(uut.sample_valid)!=(now==visit && slot==4))fail("PCM sample timing");
    if(now==visit){
        if(slot==4){
            if(uint16_t(sum)!=uut.pcm)fail("PCM mix",uut.pcm,uint16_t(sum));
            held=sum;
            ++mixed;
            slot=0;sum=0;visit=first_visit(mixed+1);
        }else{
            auto &v=voices[slot++];
            cursor=end=0;
            if(v.pending>=0){
                const unsigned base=0xc000+8*v.pending;
                auto word=[](unsigned at){return media.at(at)+256*media.at(at+1);};
                reads[end++]=base/4;
                reads[end++]=base/4+1;
                v.start=word(base)+65536*word(base+2);
                v.left=word(base+4);
                v.pending=-1;
            }
            if(v.left){
                reads[end++]=v.start/4;
                sum+=(int(media.at(v.start++))-128)*64;
                --v.left;
            }
            if(!end)visit=now+2;
        }
    }
    if(uut.fire){
        const auto target=(uut.sound>>8)&3;
        if(target<slot)++overlaps;
        voices[target].pending=uut.sound&63;
        ++receiver->events;
    }
    if(now>visit+128)fail("PCM read timeout");
    ++now;
}
static void link_clock(){
    const unsigned h=uut.col,v=uut.row;
    if(!h&&v==720)++fields;
    const unsigned field=fields-1;
    // The asynchronous sample bridge and the raw raster both reach the
    // packet engine four pixel clocks later. Compare the serialized symbols
    // after its additional three output stages and the registered output.
    if(h==320 || (h==920 && !(v%15)))receiver->pcm(held,held,h,field);
    constexpr unsigned delay=8; // Sample just BEFORE the rising edge.
    if(field<1 || (field==1&&v==720&&h<delay))return;
    unsigned x=(h+1650-delay)%1650,y=h<delay?(v+749)%750:v;
    if(x<1280&&y<720){
        unsigned color=decode(uut.symbols>>20,red)<<16 |
            decode((uut.symbols>>10)&1023,green)<<8 | decode(uut.symbols&1023,blue);
        if(index_now>=0){
            const uint32_t raw=frames[index_now].image[(y/4)*320+(x/4)];
            const uint32_t want=(raw&255)<<16 | (raw&0xff00) | ((raw>>16)&255);
            if(color!=want)fail("Decoded pixel",color,want);
            ++decoded;
        }
    }else{
        receiver->blank(x,y,uut.symbols,field-(h<delay&&v==720));
        red=green=blue=4;
    }
    if(x==1649&&y==719)++scanned;
}
static void check(bool ok,const char *why) {
    if(!ok) {
        printf("at cycle %llu pc %04x, state %u, tick %u\n",
            (unsigned long long)cycles,uut.view[2]&0xffff,(uut.view[5]>>24)&15,uut.view[2]>>16);
        throw std::runtime_error(why);
    }
}
static void edge() {
    auto now=std::min(next_p,next_o);
    bool video=now==next_p,osc=now==next_o;
    if(video){
        if(!uut.clk&&!uut.reset)link_clock();
        uut.clk=!uut.clk;next_p+=4;
    }
    if(osc) {
        if(!uut.osc&&!uut.boot)sound_clock();
        uut.osc=!uut.osc;next_o+=11;
        if(uut.osc && uut.retire && uut.running) {
            hash=((hash<<3)|(hash>>29)) ^ (uut.ir<<16|uut.a);
            instructions++;
        }
    }
    uut.eval();
    if(osc && uut.osc){
        cycles++;
        if(uut.sample_valid) {sounds++;if(uut.pcm)audio++;}
    }
    if(video && uut.clk && index_now>=0 && uut.active && pixels<1280*720) {
        int x=pixels%1280,y=pixels/1280;
        uint32_t src=frames[index_now].image[(y/4)*320+(x/4)];
        uint32_t color=(src&255)<<16 | (src&0xff00) | ((src>>16)&255);
        if(uut.rgb!=color && bad_pixels++<3)
            printf("   HDMI (%d,%d) got %06x expected %06x\n",x,y,uut.rgb,color);
        pixels++;
    }
}
static void run(int clocks) {
    auto stop=cycles+clocks;
    while(cycles<stop)edge();
}
static void cmd(uint16_t op) {
    uut.command=op;uut.strobe=1;
    run(1);
    uut.strobe=0;run(2);
}
static void serial(uint8_t a){
    uut.rx=0;run(234);
    for(int i=0;i<8;i++){uut.rx=(a>>i)&1;run(234);}
    uut.rx=1;run(234);
}
static void report(const Frame& f) {
    std::array<uint8_t,7> buf={0xd6,(uint8_t)f.key,(uint8_t)(f.key>>8),
        (uint8_t)f.turn,(uint8_t)f.warp,(uint8_t)f.command,0};
    for(int j=0;j<6;j++) {
        buf[6]^=buf[j];
        for(int k=0;k<8;k++)buf[6]=(buf[6]<<1)^((buf[6]&128)?7:0);
    }
    serial(0xc0);
    for(uint8_t v:buf) {
        if(v==0xc0 || v==0xdb){serial(0xdb);serial(v==0xc0?0xdc:0xdd);}
        else serial(v);
    }
    serial(0xc0);
}
int main(int argc,char** argv) {
    Verilated::commandArgs(argc,argv);
    setbuf(stdout,nullptr);
    prepare();
    std::ifstream banks("build/d16/media.bin",std::ios::binary);
    media.assign(std::istreambuf_iterator<char>(banks),{});
    check(media.size()>0x540000,"Missing audio reference");
    const int length=argc>1?std::atoi(argv[1]):0;
    check(length>0,"Missing reference count");
    const unsigned mode=argc>2?std::atoi(argv[2]):14; // E863 and Beacon, held 8E
    check(mode==6 || mode==7 || mode==14 || mode==15,"Unsupported HDMI timing");
    HdmiReceiver link(mode,0,false);
    receiver=&link;
    auto nextFrame=[](int n){
        check(bool(std::cin.read((char*)&frames[n%3],sizeof(Frame))),"Incomplete ISA frame");
    };
    nextFrame(0);
    uut.rx=1;uut.boot=1;uut.reset=1;
    run(12);uut.boot=0;uut.reset=0;
    run(8500);
    cmd(0xad80 | mode);
    // The real loader checks the mode and PCM enable at page 1 before it
    // transfers the cartridge. Allow the request to cross vertical blank.
    cmd(0xae01);
    run(450000);
    check((uut.view[9]&0x8ff)==(0x880 | mode),"HDMI profile not acknowledged");
    cmd(0xae00);
    uut.payload[0]=0x1b8000;cmd(0xd101);
    for(int i=0;i<8;i++)uut.payload[i]=0x03020100+0x04040404*i;
    cmd(0xd102);run(100);
    uut.payload[0]=0x1b8000;uut.payload[1]=8;cmd(0xd103);run(100);
    check(uut.view[1]==0x91267e8a,"SDRAM upload CRC mismatch");
    uut.payload[0]=0x4716;cmd(0xd104);
    auto prior=cycles;
    for(int j=0;j<length;j++){
        auto &e=frames[j%3];
        if(j+1<length){nextFrame(j+1);report(frames[(j+1)%3]);}
        while((int)(uut.view[2]>>16)==j){
            edge();
            check(cycles-prior<5500000,"No frame");
            check(!(uut.view[0]&(3<<24)),"CPU halted or missed video deadline");
        }
        check(uut.view[6]==unsigned(std::min(j+1,length-1)),"Missing or rejected input report");
        if(j>0)check(pixels==1280*720 && !bad_pixels,"Scanout differs");
        pixels=bad_pixels=0;
        index_now=j%3;
        printf("Frame %2d, %7llu cycles (%7u work), %6u instructions, %08x, UART %d/%d, %d nonzero PCM samples\n",
            j+1,(unsigned long long)(cycles-prior),uut.view[5]&0xffffff,instructions,
            uut.view[4],uut.view[6]&65535,uut.view[6]>>16,audio);
        prior=cycles;
        int bad=0;
        for(int i=0;i<4096;i++) {
            uut.inspect_ram=i;uut.eval();
            if(uut.observed!=e.ram[i] && bad++<6)printf("   RAM[%04x] got %04x expected %04x\n",i,uut.observed,e.ram[i]);
        }
        if(e.trace!=hash || e.count!=instructions || uut.view[4]!=e.signature)
            printf("   retired hash %08x != %08x, expected %d instructions, frame %08x\n",hash,e.trace,e.count,e.signature);
        check(!bad && e.trace==hash && e.count==instructions && e.signature==uut.view[4],"CPU or frame mismatch");
        instructions=hash=0;
    }
    run(450000);
    check(pixels==1280*720 && !bad_pixels,"Final HDMI scanout differs");
    check(sounds>300,"Missing sound clock");
    check(std::cin.peek()==EOF,"Unexpected extra ISA frames");
    if(argc>3)check(audio>100,"Silent weapon");
    receiver->summary(scanned);
    check(decoded>=921600ull*length,"Too few decoded HDMI pixels");
    printf("PASS. Decoded %llu RGB pixels, %u mixer samples checked against cartridge data.\n",decoded,mixed);
    printf("%u effects arrived after their voice was selected during mixing.\n",overlaps);
    printf("Passed CPU, SDRAM (%u reads, %u writes), frame store and 720p scanout.\n",uut.reads,uut.writes);
}
