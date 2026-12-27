// Compare the Verilated production computer with an input stream from
// tests/scanout.js. Check instructions, real page handshakes, pixel timing
// and every TMDS character before the device-specific serializer.
#include "Vscanout.h"
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <vector>

using Word = uint16_t;
using Count = unsigned long long;
static unsigned frame, column, line, step;
[[noreturn]] static void fail(const char *what, unsigned got=0, unsigned want=0) {
    std::fprintf(stderr,"Scanout %u, raw (%u,%u), step %u: %s (got 0x%x expected 0x%x)\n",
                 frame,column,line,step,what,got,want);
    std::exit(1);
}
static void readWords(Word *p, size_t count) {
    if (std::fread(p,sizeof(Word),count,stdin)!=count) fail("short vector stream");
#if __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__
    for (size_t i=0;i<count;++i) p[i]=__builtin_bswap16(p[i]);
#endif
}

struct Frame {
    std::array<Word,16> h;
    std::vector<Word> states;
    std::array<Word,57600> pixels;
    unsigned instructions;
    void load(Vscanout &t, unsigned expected) {
        readWords(h.data(),h.size());
        instructions=h[4]+(unsigned(h[5])<<16);
        if (h[0]!=0xc016 || h[6]!=expected || instructions==0 || instructions>150000)
            fail("bad frame header");
        states.resize(instructions*6);
        readWords(states.data(),states.size());
        readWords(pixels.data(),pixels.size());
        t.controls=h[2]; // captured for the next frame at swap
        t.aux=h[3];
    }
    void retiring(Vscanout &t) const {
        if (step>=instructions) fail("extra instruction");
        const Word *r=states.data()+6*step;
        if (t.pc!=r[0]) fail("PC",t.pc,r[0]);
        if (t.a!=r[1]) fail("A",t.a,r[1]);
        if (t.x!=r[2]) fail("X",t.x,r[2]);
        if ((t.sp|(t.rp<<5))!=r[3]) fail("SP/RP",t.sp|(t.rp<<5),r[3]);
        if (t.ir!=r[4]) fail("IR",t.ir,r[4]);
        const unsigned address=t.store ? t.address : 0xffff;
        if (address!=r[5]) fail("RAM write",address,r[5]);
        if (t.keys!=h[1]) fail("latched keys",t.keys,h[1]);
        ++step;
    }
    void swapped(Vscanout &t) const {
        if (step!=instructions || t.cost!=h[4]) fail("instruction count",step,instructions);
        if (t.ticks!=h[6] || t.pc!=h[7] || t.a!=h[8] || t.x!=h[9] ||
            (t.sp|(t.rp<<5))!=h[10] || t.keys!=h[2] || t.port_out!=h[11] ||
            t.style!=(h[11]&3) || t.sound!=h[12] || t.objects!=h[13] ||
            t.frame_hash!=h[14]) fail("post-SHOW state");
    }
};

// Invert payload polarity, recover data from adjacent differences and
// validate DC bias. The table is indexed by incoming half-disparity + 4
// and the received ten-bit word. It contains no transmitter implementation.
struct Decoded { int data=-1, next=0; };
static Decoded decoder[9][1024];
static constexpr unsigned control[]={0x354,0x0ab,0x154,0x2ab};
static void prepare() {
    for (int b=-4;b<=4;b++) for (unsigned s=0;s<1024;s++) {
        if (s==control[0]||s==control[1]||s==control[2]||s==control[3]) continue;
        const unsigned prefix=(s&255)^((s&512)?255:0);
        if (__builtin_popcount((prefix^(prefix>>1))&127)>3) continue;
        const int delta=__builtin_popcount(s&255)-4;
        if ((b==0 || delta==0) ? (s>>8!=1 && s>>8!=2) : (b*delta>=0)) continue;
        const int next=b+__builtin_popcount(s)-5;
        if (next < -4 || next > 4) continue;
        const int recovered=(prefix^((prefix<<1)&255)^((s&256)?0:254));
        decoder[b+4][s]={recovered,next+4};
    }
}
static void receive(unsigned word,int &bias,int expected) {
    const Decoded &out=decoder[bias][word];
    if (out.data!=expected) fail("TMDS data or polarity",word,expected);
    bias=out.next;
}
static Frame slots[2];
#ifdef CHECK_AUDIO
#include "hdmi_receiver.hpp"
#endif

int main(int argc,char **argv) {
#ifdef CHECK_AUDIO
    if (argc<3 || argc>4) fail("need HDMI mode and frame count");
    HdmiReceiver receiver(std::atoi(argv[1]),argc==4 ? std::atoi(argv[3]) : 0);
    ++argv;
#else
    if (argc!=2) fail("need frame count");
#endif
    const unsigned count=std::atoi(argv[1]);
    if (!count || count>65534) fail("frame count out of bounds");
    prepare();
    VerilatedContext context;
    context.threads(1);
    Vscanout t(&context);
    t.sys=t.clk=0;
    t.reset=t.enable=1;
    t.controls=t.aux=0;
#ifdef CHECK_AUDIO
    t.link_strobe=0;
    t.link_command=0xad80|receiver.profile;
#endif
    t.eval();
    for (int i=0;i<12;i++){
        t.sys=t.clk=1;t.eval();
        t.sys=t.clk=0;t.eval();
    }
    t.reset=0;
    slots[0].load(t,1);
    unsigned swaps=0;
    Count executed=0,active=0,blank=0,stores=0;
    int red=4, green=4, blue=4;
    // Start in vertical blank with an empty page. After the first real
    // frame interval the first request is acknowledged. Drain the final
    // clocks to see the last words through both video pipelines.
    constexpr unsigned width=1650, height=750;
#ifdef CHECK_AUDIO
    constexpr unsigned latency=7;
#else
    constexpr unsigned latency=6;
#endif
    for (frame=0;frame<=count+1;frame++) {
        const auto &scan=slots[(frame+1)%2];
        const unsigned end=frame<=count?width*height:latency;
        for(unsigned k=0;k<end;k++){
            column=k%width;
            line=(720+k/width)%height;
            if (t.col!=column || t.row!=line) fail("raster position");
            t.clk=1;
            t.sys=0;
            t.eval();
            if (t.halted || t.excess || t.overrun) fail("processor or scanline fault");
            if (k==0) {
                if (frame>=2 && t.picture!=slots[frame%2].h[15])
                    fail("completed scan hash",t.picture,slots[frame%2].h[15]);
                if (frame>0 && frame<=count &&
                    (t.page!=(frame&1) || t.page!=t.request || swaps!=frame-1))
                    fail("missing page request at blanking");
            }
            if (frame>1 || (frame==1 && k>=latency)) {
                const int sx=column<latency ? column+width-latency : column-latency;
                const int sy=column<latency ? (line+height-1)%height : line;
                if (sx<1280 && sy<720) {
                    const Word pixel=scan.pixels[(sy>>2)*320+(sx>>2)];
                    const int r=pixel>>11,g=(pixel>>5)&63,b=pixel&31;
                    receive(t.symbols>>20,red,(r<<3)|(r>>2));
                    receive((t.symbols>>10)&1023,green,(g<<2)|(g>>4));
                    receive(t.symbols&1023,blue,(b<<3)|(b>>2));
                    ++active;
                } else {
#ifdef CHECK_AUDIO
                    receiver.blank(sx,sy,t.symbols,frame-(column<latency));
#else
                    const unsigned sync=(sx>=1390&&sx<1430)|((sy>=725&&sy<730)<<1);
                    const unsigned expected=(control[0]<<20)|(control[0]<<10)|control[sync];
                    if (t.symbols!=expected) fail("control period",t.symbols,expected);
#endif
                    red=green=blue=4;
                    ++blank;
                }
            }
            // With distinct rising edges the order is all that matters.
            // Four 27 MHz edges fit between eleven 74.25 MHz pixel edges.
            // Only positive clock edges are used by the tested design.
            const bool rising=(0x129>>(k%11))&1; // after pixels 0,3,5,8
            const bool swap=rising && t.swap;
#ifdef CHECK_AUDIO
            // The production TV profile must work without any USB request.
            t.link_strobe=receiver.profile!=14 && frame==0 && k==33;
            receiver.pixel(rising && t.retire && t.ir==15,t.a,line,column,frame);
#endif
            if (rising && t.retire) {
                if (swaps>=count) fail("retired beyond stream");
                slots[swaps%2].retiring(t);
                ++executed;
                if (t.store) ++stores;
            }
            t.clk=0;
            t.sys=rising;
            t.eval();
            if (swap) {
                slots[swaps%2].swapped(t);
                step=0;
                if (++swaps<count) slots[swaps%2].load(t,swaps+1);
                else t.enable=0;
            }
        }
        if (frame && frame%100==0 && frame<=count) {
            std::printf("Scanout %u/%u frames\n",frame,count);
            std::fflush(stdout);
        }
    }
    t.final();
#ifdef CHECK_AUDIO
    receiver.summary(count);
#endif
    if (std::fgetc(stdin)!=EOF || swaps!=count || active!=921600ull*count ||
        blank!=(width*height-921600ull)*count) fail("incomplete scan");
    std::printf("PASS scanout %u frames, %llu instructions, %llu RAM stores, %llu active and %llu blanking pixel clocks, %llu TMDS symbols\n",
                count,executed,stores,active,blank,3*(active+blank));
}
