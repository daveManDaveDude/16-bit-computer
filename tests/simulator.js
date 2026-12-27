/* Headless cross-checks for the same modules bundled into Genesis.html. */
"use strict";
const assert=require("node:assert/strict");
require("../web/machine.js");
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
    for(const key of ["pc","a","x","sp","rp","steps","ram","stack","returns","front","sound","output"])
        assert.deepEqual(gates[key],isa[key],"NAND mismatch in "+key);
    const net=isa.fabric;
    assert.deepEqual(replay(isa.previous,net.events(isa.previous,isa.sample)),isa.sample);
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
assert.equal(isa.frame(0,new Set([pc])),false);
assert.equal(isa.pc,pc);
assert.equal(isa.frame(0,new Set([pc]),true),true);
const stuck=new G16.Computer({rom:[0x8000]},net);
assert.throws(()=>stuck.frame(),/No SHOW or HALT/);
assert.equal(stuck.steps,150000);
const serial=stuck.captureId;
stuck.capture();stuck.capture();
assert.equal(stuck.captureId,serial+2);
assert.notEqual(stuck.sample,stuck.previous);
assert.deepEqual(stuck.sample,stuck.previous);
console.log("PASS ISA and gate engines, RAM, stacks, display probes, timing and breakpoints");
