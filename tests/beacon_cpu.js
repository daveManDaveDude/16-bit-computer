/* Generate a retirement trace and page images from the G16 ISA model.
   Only generated examples enter these vectors, never a mounted PC folder. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
process.chdir(require("node:path").resolve(__dirname,".."));
require("../web/machine.js");
require("../web/beacon.js");
const data=require("../build/beacon-os.json"),net=require("../build/fabric.json");
const program=[
    "proc main()",
    "  out(0x7e0f)", "  out(65535)", "  out(4321)",
    "  out(0x7e0f)", "  out(65535)", "  out(input()+input())",
    "end",""
].join("\n");
const disc={files:[["Sum.gl",data.files["Sum.gl"]],["Probe.gl",program]],settings:0};
const machine=new G16.Beacon(data,net,disc,{mount:false,inspect});
const target="build/beacon-cpu-";
const trace=fs.openSync(target+"trace.bin","w");
const pages=fs.openSync(target+"pages.bin","w");
const buf=Buffer.alloc(10*65536);
let used=0;
function inspect(b,ir,a){
    const c=b.cpu;
    for(const word of [c.pc,ir,a,c.x,b.mode<<10|c.rp<<5|c.sp]){
        buf.writeUInt16BE(word,used);used+=2;
    }
    if(used===buf.length){fs.writeSync(trace,buf);used=0;}
}
function binary(words){
    const bytes=Buffer.alloc(words.length*2);
    for(let i=0;i<words.length;i++)bytes.writeUInt16BE(words[i],2*i);
    return bytes;
}
function present(...args){
    machine.frame(...args);
    assert.equal(machine.mode,0);
    fs.writeSync(pages,binary(machine.screen));
    fs.writeSync(pages,binary(machine.cpu.ram));
}
machine.clock=17*256+28;
present();
machine.mount();
fs.writeFileSync(target+"begin.bin",binary(machine.ram));
present();
present(0,0,0,25);
present(120,176,128);
present(120,176);
present(undefined,undefined,0,12);
assert.equal(machine.value("task"),1);
present();
assert.equal(machine.value("task"),2);
present();
assert.equal(machine.value("result"),4321);
assert.equal(machine.value("worked"),1);
assert.equal(machine.ram.at(-1),4321);
fs.writeSync(trace,buf.subarray(0,used));
fs.closeSync(trace);
fs.closeSync(pages);
fs.writeFileSync(target+"end.bin",binary(machine.ram));
console.log("Beacon 2 ISA reference,",machine.total,"instructions, 8 pages");
