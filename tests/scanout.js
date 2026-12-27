// Stream raw G16 registers before each retirement and a complete NAND
// RGB565 image at every SHOW. Nothing in this process reads the Verilog.
"use strict";
const fs=require("node:fs");
const assert=require("node:assert/strict");
const {endianness}=require("node:os");
require("../web/machine.js");
require("../web/raster.js");
require("../web/probes.js");
const cart=require("../build/game.json"),net=require("../build/fabric.json");
const cpu=new G16.Computer(cart,net),display=new G16.Display(cart.art);
const probes=new G16.Probes(cpu,display,cart.art);
display.renderer=new G16.NandRaster(display,cart.art,probes.blocks);
const [name,count]=process.argv.slice(2);
const rows=JSON.parse(fs.readFileSync("build/"+name+".json")).slice(0,Number(count));
assert.equal(rows.length,Number(count));
assert.equal(rows[0].k,0);
function send(words){
    const data=Buffer.from(words.buffer,words.byteOffset,words.byteLength);
    if(endianness()!=="LE")data.swap16();
    for(let p=0;p<data.length;)p+=fs.writeSync(1,data,p,data.length-p);
}
for(const [index,row] of rows.entries()){
    const length=row.video.cost;
    assert(length>0&&length<=150000);
    const states=new Uint16Array(length*6);
    cpu.keys=row.k;
    if(row.ch)cpu.aux=((cpu.aux^128)&128)|row.ch;
    for(let i=0;i<length;i++){
        const j=i*6,ir=cpu.rom[cpu.pc],op=ir>>12;
        states[j]=cpu.pc;states[j+1]=cpu.a;states[j+2]=cpu.x;
        states[j+3]=cpu.sp|(cpu.rp<<5);states[j+4]=ir;
        assert.equal(ir===2,i===length-1);
        cpu.step();
        states[j+5]=op===3||op===5?cpu.lastWrite:0xffff;
    }
    assert.equal(cpu.ticks,row.cpu.ticks);
    assert.equal(cpu.pc,row.cpu.pc);
    assert.equal(cpu.lastSteps,length);
    const pixels=display.render(cpu.front,cpu.mode);
    let hash=0;
    for(const p of pixels)hash=(((hash<<1)|(hash>>>15))^p)&65535;
    assert.equal(hash,row.picture);
    send(Uint16Array.of(0xc016,row.k,rows[index+1]?.k||0,cpu.aux,length&65535,length>>>16,
         cpu.ticks,cpu.pc,cpu.a,cpu.x,cpu.sp|(cpu.rp<<5),cpu.output,cpu.sound,
         cpu.front.length/2,row.video.commands,hash));
    send(states);
    send(pixels);
}
