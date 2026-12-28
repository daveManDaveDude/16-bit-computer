// Check CPU transactions and frame state against the instruction interpreter.
// A second check compares the 5,175-NAND circuit with the RTL transition at
// *every* retirement. Each bit of a uint64_t represents a separate instruction.
#include "Vscanout.h"
#include "../build/d16/processor.hpp"
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <fstream>
#include <vector>

static Vscanout cpu;
static uint16_t rom[16384],ram[4096],stack[32],links[32];
static uint64_t total,transfers,checked;
static unsigned frame;
[[noreturn]] static void fail(const char* label,uint64_t got=0,uint64_t want=0){
    std::fprintf(stderr,"Frame %u PC %04x at %llu. %s (got %llx expected %llx)\n",
        frame,cpu.pc,(unsigned long long)total,label,
        (unsigned long long)got,(unsigned long long)want);
    std::exit(1);
}
static void require(bool good,const char* why){if(!good)fail(why);}

static uint16_t samples[B_COUNT][64];
static unsigned n;
static uint64_t wire[base+count];
// Transpose four groups of 16 words. Each pass exchanges two submatrices
// across the diagonal, first single bits, then pairs, nibbles and bytes.
static void columns(const uint16_t *data,uint64_t *v){
    for(unsigned i=0;i<16;i++)
        v[i]=data[i]|uint64_t(data[i+16])<<16|uint64_t(data[i+32])<<32|uint64_t(data[i+48])<<48;
    for(unsigned d=1;d<16;d*=2){
        const uint64_t mask=~uint64_t(0)/((1u<<d)+1);
        for(unsigned i=0;i<16;i++)if(!(i&d)){
            uint64_t t=(v[i]>>d ^ v[i+d])&mask;
            v[i]^=t<<d;
            v[i+d]^=t;
        }
    }
}
static void settle(){
    if(!n)return;
    const uint64_t mask=~uint64_t(0)>>(64-n);
    wire[0]=0;wire[1]=~uint64_t(0);
    uint64_t bits[16];
    for(unsigned b=0;b<nInputs;b++){
        columns(samples[b],bits);
        for(unsigned j=0;j<buses[b].width;j++)wire[buses[b].pin[j]]=bits[j];
    }
    for(unsigned i=0;i<count;i++)
        wire[base+i]=~(wire[gates[i][0]]&wire[gates[i][1]]);
    for(unsigned b=nInputs;b<B_COUNT;b++){
        columns(samples[b],bits);
        for(unsigned j=0;j<buses[b].width;j++){
            uint64_t v=wire[buses[b].pin[j]],bad=(bits[j]^v)&mask;
            if(bad){
                unsigned k=__builtin_ctzll(bad);
                std::fprintf(stderr,"NAND mismatch at instruction %llu PC %04x IR %04x pin %u\n",
                    (unsigned long long)(checked+k+1),samples[B_pc][k],samples[B_ir][k],j);
                fail(buses[b].name,(v>>k)&1,(bits[j]>>k)&1);
            }
        }
    }
    checked+=n;n=0;
}
static void rise(){cpu.clk=1;cpu.eval();}
static void fall(){cpu.clk=0;cpu.eval();}
static uint32_t trace,flow;
static std::vector<uint32_t> bus;
static unsigned cursor;
static void retire(){
    const unsigned pc=cpu.pc, a=cpu.a, x=cpu.x, sp=cpu.sp, rp=cpu.rp;
    require(cpu.phase==0 && cpu.rom_addr==pc && !cpu.halted,"Fetch");
    const unsigned ir=rom[cpu.rom_addr];
    trace=((trace<<3)|(trace>>29))^(ir<<16|a);
    flow=((flow<<7)|(flow>>25))^(pc<<16|x);
    rise();cpu.rom_q=ir;fall();
    const unsigned adr=cpu.ram_addr,code=cpu.rom_addr;
    const unsigned operand=ram[adr],literal=rom[code];
    rise();cpu.ram_q=operand;cpu.rom_q=literal;
    if(ir==33){
        require(cursor<bus.size() && bus[cursor]>>16==33,"Unexpected INPUT");
        cpu.aux=bus[cursor]&65535;
    }
    fall();
    require(cpu.phase==2 && cpu.ir==ir && cpu.retire && cpu.ram_addr==adr,"Commit");
    const unsigned top=(sp+31)&31,back=(rp+31)&31,seq=(pc+1)&16383;
    require(cpu.left==stack[top] && cpu.link==links[back],"Stack or return operand");
    if(cpu.put||cpu.send||cpu.sfx||ir==33){
        const unsigned event=cpu.put?14:cpu.send?34:cpu.sfx?15:33;
        const unsigned word=event<<16|(ir==33?cpu.aux:a);
        if(cursor>=bus.size())fail("Extra bus transfer");
        if(word!=bus[cursor])fail("Bus transfer",word,bus[cursor]);
        ++cursor;
    }
    samples[B_pc][n]=pc;samples[B_a][n]=a;samples[B_x][n]=x;
    samples[B_sp][n]=sp;samples[B_rp][n]=rp;samples[B_ir][n]=ir;
    samples[B_keys][n]=cpu.keys;samples[B_ticks][n]=cpu.ticks;samples[B_aux][n]=cpu.aux;
    samples[B_ram][n]=operand;samples[B_rom][n]=literal;
    samples[B_left][n]=cpu.left;samples[B_link][n]=cpu.link;
    samples[B_address][n]=adr;samples[B_code_address][n]=code;
    samples[B_stack_index][n]=top;samples[B_return_index][n]=back;samples[B_seq][n]=seq;
    samples[B_store][n]=cpu.store;samples[B_show][n]=cpu.present;
    samples[B_put][n]=cpu.put;samples[B_out][n]=cpu.send;samples[B_sfx][n]=cpu.sfx;
    if(cpu.store)ram[adr]=a;
    rise();fall();
    const bool push=cpu.sp==((sp+1)&31),call=cpu.rp==((rp+1)&31);
    if(push)stack[sp]=a;
    if(call)links[rp]=seq;
    samples[B_push][n]=push;samples[B_call][n]=call;samples[B_halt][n]=cpu.halted;
    samples[B_next_pc][n]=cpu.pc;samples[B_next_a][n]=cpu.a;samples[B_next_x][n]=cpu.x;
    samples[B_next_sp][n]=cpu.sp;samples[B_next_rp][n]=cpu.rp;
    ++total;
    if(++n==64)settle();
}

template<class T> static void read(std::ifstream& f,T *ptr,size_t length){
    if(!f.read((char*)ptr,length*sizeof(T)))fail("Missing or incomplete reference");
}
int main(int argc,char** argv){
    Verilated::commandArgs(argc,argv);setbuf(stdout,nullptr);
    require(argc==3,"Expected frame count and optional limit");
    unsigned expected=std::atoi(argv[1]),limit=std::atoi(argv[2]);
    unsigned end=limit?std::min(limit,expected):expected;
    require(end>0,"Empty trace");
    std::ifstream code("build/d16/program.bin",std::ios::binary);
    std::ifstream input("build/d16/instructions.bin",std::ios::binary);
    read(code,rom,16384);
    cpu.reset=1;cpu.accepted=1;cpu.enable=1;fall();rise();cpu.reset=0;fall();
    for(frame=1;frame<=end;frame++){
        uint32_t h[12];read(input,h,12);
        require(h[0]==0xd016 && h[2]<=131072 && h[3] && h[3]<=2000000,"Invalid frame header");
        bus.resize(h[2]);read(input,bus.data(),bus.size());
        cpu.keys=h[1];cpu.ticks=frame-1;
        cursor=trace=flow=0;
        for(unsigned i=0;i<h[3];i++){
            require((rom[cpu.pc]==2)==(i+1==h[3]),"SHOW at unexpected instruction");
            retire();
        }
        settle();
        require(cursor==bus.size(),"Missing I/O");
        transfers+=cursor;
        if(h[4]!=trace)fail("IR/A trace",trace,h[4]);
        if(h[5]!=flow)fail("PC/X trace",flow,h[5]);
        require(cpu.pc==h[6]&&cpu.a==h[7]&&cpu.x==h[8]&&cpu.sp==h[9]&&cpu.rp==h[10]&&frame==h[11],
            "CPU registers");
        uint16_t reference[4096+64];read(input,reference,4096+64);
        for(unsigned i=0;i<4096;i++)if(ram[i]!=reference[i])fail("RAM",ram[i],reference[i]);
        for(unsigned i=0;i<32;i++)require(stack[i]==reference[4096+i] && links[i]==reference[4128+i],
                                         "Saved stack state");
        if(frame==1 || frame%250==0 || frame==end)
            std::printf("Frame %u/%u. %llu transitions, %llu I/O transfers\n",frame,end,
                (unsigned long long)checked,(unsigned long long)transfers);
    }
    if(end==expected)require(input.peek()==EOF,"Trailing data");
    require(checked==total && total>0,"Incomplete NAND comparison");
    std::printf("PASS. %llu RTL retirements checked through %u NANDs. %u frames, %llu bus transfers.\n",
        (unsigned long long)checked,count,end,(unsigned long long)transfers);
    cpu.final();
}
