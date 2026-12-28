/* Known media for the ER1 mount. Construct each expected picture by
   running the Glimmer session with the same user actions as the UART. */
"use strict";
const fs=require("node:fs"),assert=require("node:assert/strict");
require("../web/machine.js");
require("../web/beacon.js");
require("../web/screen.js");
const data=require("../build/beacon-os.json"),fabric=require("../build/fabric.json");
const b=new G16.Beacon(data,fabric),screen=new G16.BeaconDisplay(data);
const fd=fs.openSync("build/link-disc.bin","w");
const chunk=Buffer.alloc(68);
for(const [start,end] of [[0,0x4000],[0x6000,0x14000],[0x20000,0x30000]]){
    for(let i=start;i<end;i+=32){
        const part=b.ram.subarray(i,i+32);
        if(!part.some(Boolean))continue;
        chunk.writeUInt32LE(i>>5);
        part.forEach((v,k)=>chunk.writeUInt16LE(v,4+k*2));
        fs.writeSync(fd,chunk);
    }
}
fs.closeSync(fd);
if(!process.argv.includes("--station"))b.clock=17*256+28;
function key(code){b.frame(undefined,undefined,0,code);b.frame();}
function click(x,y){b.frame(x,y,128);b.frame();}
function scene(name){
    const pixels=screen.render(b);
    fs.writeFileSync("build/link-"+name+".rgba",Buffer.from(pixels.buffer));
}
b.frame();b.frame();scene("desktop");
key(25);scene("large");
key(25);assert.equal(b.value("magnify"),0);
click(120,175);scene("sum");
key(12);b.frame();assert.equal(b.value("result"),2026);scene("result");
click(120,140);scene("source");
key(12);b.frame();assert.equal(b.mode,2);scene("flight");
b.frame();scene("flight2");
b.stop();b.frame();b.frame();assert.equal(b.value("interrupted"),1);scene("return");
click(460,672);assert.equal(b.mode,3);scene("sundiver");
b.stop();b.frame();b.frame();scene("resume");
click(598,678);assert.equal(b.value("front"),4);scene("control");
let chime=0;
b.sound=id=>{chime=id;};
click(817,369);assert.equal(chime,7);scene("chime");
console.log("Generated Beacon 2 mount and desktop, Forge, Flight, Sundiver and chime references");
