// Execute both browser engines on every instruction. At each SHOW compare
// the complete architectural state against the independent Python machine.
"use strict";
const fs=require("node:fs");
const {endianness}=require("node:os");
require("../web/machine.js");
const cart=require("../build/game.json"), net=require("../build/fabric.json");
const cpu=new G16.Computer(cart,net), gate=new G16.Computer(cart,net);
const [name,count,total]=process.argv.slice(2);
const data=fs.readFileSync("build/"+name+".frames");
if(endianness()==="LE")data.swap16();
const words=new Uint16Array(data.buffer,data.byteOffset,data.length/2);
if(words.length!==4718*count)throw Error("Vector size");
let effect=[],effectGate=[];
cpu.onSound=v=>effect.push(v);
gate.onSound=v=>effectGate.push(v);
function fail(message) {
    throw Error(name+" after "+cpu.steps+" retirements, frame "+(cpu.ticks+1)+": "+message);
}
function compare(values, offset, label, length) {
    if(values.length!==length)fail(label+" length "+values.length+" vs "+length);
    for(let i=0;i<length;i++)
        if(values[i]!==words[offset+i])fail(label+"["+i+"] "+values[i]+" vs "+words[offset+i]);
}
for(let i=0;i<Number(count);i++){
    const base=i*4718, h=words.subarray(base,base+16);
    const steps=h[12]+h[13]*65536;
    cpu.keys=gate.keys=h[1];
    cpu.aux=gate.aux=h[2];
    effect=[];effectGate=[];
    for(let j=0;j<steps;j++){
        const op=cpu.rom[cpu.pc]>>>12;
        cpu.step();
        gate.gateStep();
        if(cpu.pc!==gate.pc || cpu.a!==gate.a || cpu.x!==gate.x || cpu.sp!==gate.sp || cpu.rp!==gate.rp
           || cpu.ticks!==gate.ticks || cpu.halted!==gate.halted || cpu.output!==gate.output
           || cpu.sound!==gate.sound || cpu.back.length!==gate.back.length)
            fail("NAND retirement disagrees with ISA");
        if((op===3||op===5) && (cpu.lastWrite!==gate.lastWrite ||
             cpu.ram[cpu.lastWrite]!==gate.ram[gate.lastWrite]))fail("store address or data");
    }
    for(const m of [cpu,gate]){
        if(m.halted||m.ticks!==h[0]||m.pc!==h[4]||m.a!==h[5]||m.x!==h[6]||m.sp!==h[7]||m.rp!==h[8]||
           m.sound!==h[9]||m.output!==h[10]||m.lastSteps!==steps||m.rom[m.pc]!==h[14]||m.mode!==(h[10]&3))
            fail("CPU frame snapshot");
        compare(m.ram,base+16,"RAM",4096);
        compare(m.stack,base+4112,"operand stack",32);
        compare(m.returns,base+4144,"return stack",32);
        compare(m.front,base+4176,"display list",h[11]);
        compare(m===cpu?effect:effectGate,base+4686,"SFX",h[15]);
    }
    if((i+1)%250===0)console.log("NAND "+name+" "+(i+1)+"/"+count+" frames");
}
if(cpu.steps!==Number(total)||gate.steps!==cpu.steps)fail("total instructions");
console.log("PASS NAND and JS ISA "+name+" "+total+" retirements");
