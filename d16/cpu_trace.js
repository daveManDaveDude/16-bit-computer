// Emit the ISA machine's complete device conversation. The CPU test runs
// the real G16 core at full instruction speed with these device responses.
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),d=require("./machine")();
const c=d.cpu,episode=process.argv.includes("--episode");
const file=fs.openSync("build/d16/instructions.bin","w");
const frames=require(episode?"../build/d16/episode.json":"../build/d16/playtest.json");
assert.equal(frames.length,episode?11088:603);
const bus=new Uint32Array(131072);
let events=0,trace=0,address=0,retired=0,total=0;
const step=d.step.bind(d);
d.step=()=>{
    const ir=c.rom[c.pc],a=c.a;
    trace=(trace<<3|trace>>>29)^(ir<<16|a);
    address=(address<<7|address>>>25)^(c.pc<<16|c.x);
    const show=step();
    if(ir===14 || ir===15 || ir===33 || ir===34){
        assert(events<bus.length);
        bus[events++]=ir<<16|(ir===33?c.aux:a);
    }
    return show;
};
const send=a=>fs.writeSync(file,new Uint8Array(a.buffer,a.byteOffset,a.byteLength));
try{
    for(const f of frames){
        trace=address=events=0;
        d.run(f.keys,f.mouse,0,false);
        for(const k of ["health","ammo","level","kills"])assert.equal(d.get(k),f[k]);
        assert.equal(d.get("px"),f.x);
        assert.equal(d.get("py"),f.y);
        assert.equal(d.get("ang"),f.angle);
        assert.deepEqual(d.events,f.events);
        send(new Uint32Array([0xd016,f.keys,events,c.lastSteps,trace,address,c.pc,c.a,c.x,c.sp,c.rp,c.ticks]));
        send(bus.subarray(0,events));
        send(c.ram);send(c.stack);send(c.returns);
        retired+=c.lastSteps;
        total+=events;
    }
}finally{fs.closeSync(file);}
console.log("G16 ISA reference",frames.length,"frames,",retired,"instructions,",total,"I/O transfers.");
