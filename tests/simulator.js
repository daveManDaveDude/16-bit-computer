/* Headless cross-checks for the same modules bundled into Genesis.html. */
"use strict";
const assert=require("node:assert/strict");
require("../web/machine.js");
require("../web/effects.js");
require("../web/probes.js");
const cart=require("../build/game.json"),net=require("../build/fabric.json");
const isa=new G16.Computer(cart,net),gates=new G16.Computer(cart,net);
const display=new G16.Display(cart.art),scope=new G16.Probes(isa,display,cart.art);
function replay(base,events) {
    const current=base.slice();
    for(const set of events) for(const pin of set)current[pin]^=1;
    return current;
}
for(const mask of [0,4,6]){
    isa.frame(mask);gates.keys=mask;
    while(gates.ticks!==isa.ticks) {
        gates.gateStep();
        assert(gates.steps<=isa.steps);
    }
    for(const key of ["pc","a","x","sp","rp","steps","ram","stack","returns","front","sound","output",
                      "priorStack","priorReturns","priorRam","stackWritten","returnsWritten","written"])
        assert.deepEqual(gates[key],isa[key],"NAND mismatch in "+key);
    const net=isa.fabric;
    assert.deepEqual(replay(isa.previous,net.events(isa.previous,isa.sample)),isa.sample);
    const trace=net.instructionTrace(isa.previous,isa.sample);
    assert.deepEqual(replay(trace.before,trace.events),isa.sample);
    assert.deepEqual(trace.current,isa.sample);
    for(const {wire,start,end} of net.pulses(trace)) {
        assert(trace.events[start-1].includes(wire)&&trace.events[end-1].includes(wire));
        assert(!trace.phases.some(p=>p.at>start&&p.at<=end));
    }
    isa.capture(true);
    assert.equal(net.read("ir",isa.previous),2);
    assert.equal(isa.previous[1],1);
    assert.deepEqual(net.instructionTrace(isa.previous,isa.sample).current,isa.sample);
    assert.equal(net.read("pc",isa.sample),isa.pc);
}
// A NAND detects two simultaneous highs while the inverter catches up.
const hazard=new G16.Fabric({start:3,inputs:{d:[2]},names:{d:[2],q:[4]},regions:{},gates:[[2,2],[2,3]]});
const short=hazard.trace(hazard.drive({d:0}),[["Data",{d:1}]]);
assert.deepEqual(hazard.pulses(short),[{wire:4,start:2,end:3}]);
assert.equal(hazard.read("q",short.before),1);
assert.equal(hazard.read("q",short.current),1);
assert.equal(hazard.read("q",replay(short.before,short.events.slice(0,2))),0);
const stable=hazard.trace(hazard.drive({d:1}),[["First",{d:0}],["Second",{d:1}]]);
assert(!hazard.pulses(stable).some(p=>p.wire===3));
for(const [name,[bank,oldBank,written]] of Object.entries(scope.banks)){
    for(let i=0;i<isa[bank].length;i+=bank==="ram"?23:1){
        scope.address=i;
        const event=scope.sample(name);
        const hw=scope.blocks.cells;
        assert.equal(hw.read("q",event.before),isa[oldBank][i]);
        assert.equal(hw.read("q",event.current),isa[bank][i]);
        assert.equal(hw.read("enable",event.current),isa[written][i]);
    }
}
scope.address=0;
for(const name of Object.keys(scope.registers)){
    scope.register=name;
    const event=scope.sample("Register latches");
    const key=isa.fabric.net.names["next_"+name]?"next_"+name:name;
    assert.equal(scope.blocks.cells.read("q",event.current),isa.fabric.read(key,isa.sample));
}
for(let i=0;i<256;i++) {
    const a=i*113,d=i*221;
    assert.equal(G16.clockWord(a,d),d);
    const {before,events}=scope.storage(a,d,i%2);
    const result=replay(before,events);
    assert.equal(scope.blocks.cells.read("q",result),i%2?d:a);
    assert.deepEqual(result,scope.blocks.cells.values);
}
for(const [x,y] of [[0,0],[160,155],[160,0],[123,149],[319,179],[16,64],[65,6],[75,7]]){
    scope.h=x*4;scope.v=y*4;
    for(const [name,k] of Object.entries(scope.menu)) {
        const {before,events}=scope.sample(name),hw=scope.blocks[k];
        assert.deepEqual(replay(before,events),hw.values,name+" delay trace");
        if(k==="mixer")assert.equal(hw.read("colour"),display.frame[y*320+x]);
        if(k==="beam")assert.equal(hw.read("sky_address"),y*320+x);
        if(k==="object"&&display.index[y*320+x]) {
            assert.equal(hw.read("write"),1);
            assert.equal(hw.read("pixel"),display.index[y*320+x]);
        }
    }
}
const pc=isa.pc;
for(let id=1;id<=8;id++) {
    scope.voiceId=id;
    for(const t of [0,1,31,32,127,129,191,192,257,65535]) {
        scope.sampleNumber=t;
        const {before,events}=scope.sample("Effect voice");
        const voice=scope.blocks.voice,pcm=scope.pcm;
        assert.deepEqual(replay(before,events),voice.values);
        assert.equal(G16.signed(voice.read("left")),pcm.left[scope.sampleNumber]);
        assert.equal(G16.signed(voice.read("right")),pcm.right[scope.sampleNumber]);
        for(const n of [0,5,27,31]){
            scope.character=n;
            const packet=scope.sample("HDMI audio packet"),hw=scope.blocks.island;
            assert.deepEqual(replay(packet.before,packet.events),hw.values);
            assert.equal(hw.read("character"),n);
            assert.equal(hw.read("blue_nibble")>>3,Number(n!==0));
            assert.equal(hw.read("paired"),Number((scope.sampleNumber&15)<2));
        }
    }
}
assert.equal(isa.frame(0,new Set([pc])),false);
assert.equal(isa.pc,pc);
assert.equal(isa.frame(0,new Set([pc]),true),true);
const stop=new G16.Computer({rom:[0x1ABC,0x3FE2,0x2FE2,3,0xc006,2,7]},net);
for(const [at,expected] of [[2,1],[4,3],[6,4],[5,6]]){
    assert.equal(stop.frame(0,new Set([at]),true),false);
    stop.capture(true);
    assert.equal(stop.fabric.read("pc",stop.previous),expected);
    assert.equal(stop.fabric.read("pc",stop.sample),at);
    if(at===2) {
        assert.equal(stop.fabric.read("ram",stop.previous),0);
        assert.equal(stop.fabric.read("ram",stop.sample),0xABC);
    }
}
stop.reset();stop.capture(true);
assert.deepEqual(stop.previous,stop.sample);
const stuck=new G16.Computer({rom:[0x8000]},net);
assert.throws(()=>stuck.frame(),/No SHOW or HALT/);
assert.equal(stuck.steps,150000);
const serial=stuck.captureId;
stuck.capture();stuck.capture();
assert.equal(stuck.captureId,serial+2);
assert.notEqual(stuck.sample,stuck.previous);
assert.deepEqual(stuck.sample,stuck.previous);
console.log("PASS ISA and gate engines, RAM, stacks, display probes, timing and breakpoints");
