#include "Vscanout.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <string>
#include <stdexcept>
#include <vector>

static Vscanout gpu;
static std::vector<uint32_t> ram(1<<21);
static int pending=0, cycles=0, reads=0;
static void clock_gpu() {
    gpu.clk=0; gpu.eval();
    gpu.ack=0;
    if(pending) {
        if(!--pending) gpu.ack=1;
    } else if(gpu.req) {
        pending=6;
        if(gpu.we)ram[gpu.address]=gpu.data;
        else {gpu.q=ram[gpu.address];reads++;}
    }
    gpu.eval();
    gpu.clk=1; gpu.eval();
    if(++cycles>6000000) throw std::runtime_error("GPU hung");
}
static void wait_ready() {
    while(!gpu.done)clock_gpu();
    clock_gpu();
}
int main(int argc,char** argv) {
    Verilated::commandArgs(argc,argv);
    for(auto name:{"build/d16/horizon.hex","build/d16/reciprocal.hex"}){
        if(!std::ifstream(name)){
            std::fprintf(stderr,"Missing projection ROM %s. Run python -m d16.verify.\n",name);
            return 2;
        }
    }
#ifdef RESIDENT
    const bool stream=argc==2 && std::string(argv[1])=="--episode";
    std::ifstream cases;
    if(!stream)cases.open("build/dock/frames.bin",std::ios::binary);
    std::istream &file=stream?std::cin:cases;
    std::ifstream media("build/dock/logical.bin",std::ios::binary);
    const char *observed="build/dock/observed.idx";
#else
    const bool stream=false;
    std::ifstream file("build/d16/frames.bin",std::ios::binary);
    std::ifstream media("build/d16/media.bin",std::ios::binary);
    const char *observed="build/d16/observed.idx";
#endif
    if(!media || !file) return 2;
    media.read((char*)ram.data(),ram.size()*4);
    uint16_t reg[32];
    int n=0, errors=0;
    unsigned long long transactions=0, elapsed=0;
    gpu.reset=1; clock_gpu();clock_gpu();
    gpu.reset=0; gpu.page=0;
    while(file.read((char*)reg,sizeof(reg))) {
        if(!stream && argc>1 && n>=std::atoi(argv[1])) break;
        file.read((char*)(ram.data()+0x50000),0x9000);
        std::array<uint8_t,57600> frame;
        file.read((char*)frame.data(),frame.size());
        if(!file)return 3;
        for(int i=0;i<20;i++) {
            gpu.wr=1; gpu.slot=i; gpu.d=reg[i]; clock_gpu();
        }
        gpu.wr=0; gpu.load=1;clock_gpu();gpu.load=0;
        wait_ready();
        cycles=reads=0;
        gpu.show=1;clock_gpu();gpu.show=0;
        wait_ready();
        transactions+=reads;
        elapsed+=cycles;
        int bad=0;
        for(int y=0;y<180;y++)for(int x=0;x<320;x++) {
            int i=y*320+x;
            uint8_t c=ram[0x1f0000+(y>>2)*320+x]>>((y&3)*8);
            if(c!=frame[i] && bad++<4)
                printf("  (%d,%d) got %u, expected %u\n",x,y,c,frame[i]);
            frame[i]=c;
        }
        ++n;
        if(!stream || n%100==0 || bad){
            printf("%2d E1M%d %6d reads, %7d clocks, %08x: %d differing pixels\n",n,reg[0],reads,cycles,gpu.signature,bad);
            fflush(stdout);
        }
        if(bad) {
            errors++;
            if(errors==1)std::ofstream(observed,std::ios::binary).write((char*)frame.data(),frame.size());
        }
    }
#ifdef RESIDENT
    if(n!=(stream?11088:132) || file.gcount()!=0 || file.bad()) return 4;
#endif
    if(!errors && n)
        printf("PASS %d views, %d pixels, %llu memory reads, %llu clocks\n",
            n,n*320*180,transactions,elapsed);
    return errors || !n;
}
