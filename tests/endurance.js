// Execute both browser engines on every instruction. At each SHOW compare
// the complete architectural state against the independent Python machine.
"use strict";
const fs=require("node:fs");
const {endianness}=require("node:os");
require("../web/machine.js");
require("../web/raster.js");
require("../web/probes.js");
const cart=require("../build/game.json"), net=require("../build/fabric.json");
const cpu=new G16.Computer(cart,net), gate=new G16.Computer(cart,net);
const refDisplay=new G16.Display(cart.art),gateDisplay=new G16.Display(cart.art);
const probes=new G16.Probes(gate,gateDisplay,cart.art);
gateDisplay.renderer=new G16.NandRaster(gateDisplay,cart.art,probes.blocks);
const refPixels=new Uint32Array(57600),gatePixels=new Uint32Array(57600);
const [name,count,total,from,until]=process.argv.slice(2);
const timed=from!==undefined, first=timed?Number(from):0,last=timed?Number(until):Number(count);
const data=fs.readFileSync("build/"+name+".frames");
if(endianness()==="LE")data.swap16();
const words=new Uint16Array(data.buffer,data.byteOffset,data.length/2);
if(words.length!==4718*count)throw Error("Vector size");
if(!(0<=first&&first<last&&last<=count))throw Error("Invalid replay range");
let reference,instant,samples,changes=0,delays=0;
if(timed){
    // Reproduce the immediately preceding SHOW at an independent range
    // boundary. The other, continuous run checks the snapshots themselves.
    gate.reset(true);
    if(first) {
        const base=(first-1)*4718,h=words.subarray(base,base+16);
        for(const m of [gate,cpu]) {
            m.a=h[5];m.x=h[6];m.sp=h[7];m.rp=h[8];
            m.keys=h[1];m.aux=h[2];m.sound=h[9];m.output=h[10];m.mode=h[10]&3;
            m.ram.set(words.subarray(base+16,base+4112));
            m.stack.set(words.subarray(base+4112,base+4144));
            m.returns.set(words.subarray(base+4144,base+4176));
            m.front=Array.from(words.subarray(base+4176,base+4176+h[11]));
            m.pc=(h[4]-1)&16383;m.ticks=(h[0]-1)&65535;
            if(m.rom[m.pc]!==2)throw Error("Expected preceding SHOW");
            if(m===gate)m.capture(false,true);
            m.pc=h[4];m.ticks=h[0];
        }
    }
    reference=new G16.Fabric(net);
    instant=Buffer.from(reference.values.buffer);
    samples=new Map([gate.previous,gate.sample].map(v=>[v,Buffer.from(v.buffer)]));
    gate.fabric.evaluate=()=>{throw Error("Timed engine bypassed event propagation");};
}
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
let expectedSteps=0;
for(let i=first;i<last;i++){
    const base=i*4718, h=words.subarray(base,base+16);
    const steps=h[12]+h[13]*65536;
    expectedSteps+=steps;
    cpu.keys=gate.keys=h[1];
    cpu.aux=gate.aux=h[2];
    effect=[];effectGate=[];
    for(let j=0;j<steps;j++){
        const op=cpu.rom[cpu.pc]>>>12;
        if(timed)reference.evaluate(cpu);
        gate.gateStep(timed);
        if(timed){
            if(!instant.equals(samples.get(gate.sample)))fail("timed CPU wire mismatch");
            const t=gate.timedTrace;
            for(const group of t.events)changes+=group.length;
            delays+=t.events.length-t.phases.length;
        }
        cpu.step();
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
    refDisplay.paint(refPixels,cpu.front,cpu.mode);
    gateDisplay.paint(gatePixels,gate.front,gate.mode);
    for(let j=0;j<refPixels.length;j++) {
        if(refPixels[j]!==gatePixels[j] || refDisplay.frame[j]!==gateDisplay.frame[j] ||
           refDisplay.index[j]!==gateDisplay.index[j] || refDisplay.object[j]!==gateDisplay.object[j])
            fail("NAND pixel, pen or object at ("+(j%320)+","+Math.floor(j/320)+")");
    }
    if((i-first+1)%(timed?100:250)===0)console.log((timed?"Delayed ":"NAND ")+name+" "+(i+1)+"/"+last+" frames");
}
if(cpu.steps!==expectedSteps||gate.steps!==cpu.steps||(!timed&&cpu.steps!==Number(total)))fail("total instructions");
if(timed)console.log("PASS delayed "+name+" "+(first+1)+".."+last+" "+cpu.steps+
    " retirements, "+changes+" CPU pin and gate transitions, "+delays+" settling delay units");
else console.log("PASS NAND and JS ISA "+name+" "+total+" retirements and "+(count*57600)+" pixels");
