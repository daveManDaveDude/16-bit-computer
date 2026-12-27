/* Drive the same time travel history as the offline debugger. */
"use strict";
const assert=require("node:assert/strict");
require("../web/machine.js");require("../web/rewind.js");
const net=require("../build/fabric.json"),cart=require("../build/game.json");
const c=new G16.RecordedComputer(cart,net),r=new G16.Rewind(c,7);
const heard=[];
c.onSound=effect=>heard.push(effect);
const states=m=>["a","x","pc","sp","rp","ticks","keys","aux","sound","output","mode",
    "steps","lastSteps","start","halted","lastWrite","ram","stack","returns","priorRam",
    "priorStack","priorReturns","stackWritten","returnsWritten","written","storeAt",
    "front","back","stats"].map(k=>structuredClone(m[k]));
const frames=[],masks=[0,4,0,5,2,1,6,4,4,5,6,0,1];
for(const [i,key] of masks.entries()){
    if(i===3||i===11) {
        const tick=c.ticks;c.keys=key;
        while(c.ticks===tick)c.gateStep(i===3);
    }else c.frame(key);
    c.aux=(i*81)&255;
    r.mark();
    frames.push(states(c));
}
const expected=heard.slice();
assert(expected.length>0);
assert.equal(r.rows.length,7);
assert.equal(r.earliest,r.rows[0].steps);
r.open();
const last=r.tip;
assert.throws(()=>r.seek(r.earliest-1),RangeError);
assert.throws(()=>r.seek(last+1),RangeError);
for(let i=6;i>=0;i--){
    r.seek(r.rows[i].steps,i%2);
    assert.deepEqual(states(c),frames[i+6]);
    assert.equal(c.fabric.read("ir",c.previous),2);
    assert.equal(c.fabric.read("pc",c.sample),c.pc);
    if(i%2)assert.deepEqual(c.timedTrace.current,c.sample);
}
// Every displayed PUT pair must be traceable to the actual instruction,
// even when neighbouring commands put the same number in the list.
r.seek(last);
const front=c.front, base=r.rows.at(-2).steps;
for(let word=0;word<front.length;word++){
    const at=r.origin(word>>1,word%2);
    assert(at>=base&&at<last);
    r.seek(at);
    assert.equal(c.rom[c.pc],14);
    assert.equal(c.back.length,word);
    assert.equal(c.a,front[word]);
    r.seek(last);
}
let writers=0;
for(let addr=0;addr<c.storeAt.length&&writers<100;addr++) {
    const at=c.storeAt[addr];
    if(at<r.earliest)continue;
    const value=c.ram[addr];
    r.seek(at,true);
    assert.equal(c.fabric.read("store"),1);
    assert.equal(c.fabric.read("address"),addr);
    assert.equal(c.a,value);
    r.seek(last);
    writers++;
}
assert(writers>=20);
assert.deepEqual(heard,expected);
assert.equal(r.commit(),false);
// Freeze in the middle of a frame. Visiting the latest position must
// restore the exact bus input, under-construction list and prior stores.
c.keys=6;
for(let i=0;i<11003;i++)c.step();
const middle=states(c);
r.open();r.seek(base+1000,true);r.seek(r.tip);
assert.deepEqual(states(c),middle);
r.seek(base+700,true);
const branch=states(c),step=c.steps;
assert.equal(r.commit(),true);
assert.equal(r.rows.at(-1).steps,base);
c.frame(c.keys);r.mark();c.frame(0);r.mark();r.open();
r.seek(step);
assert.deepEqual(states(c),branch);
// Includes INPUT, a repeated same-value store, sound and HALT.
const m=new G16.RecordedComputer({rom:[33,0x3200,0x3200,15,2,1]},net);
const t=new G16.Rewind(m);
m.aux=t.current.aux=5;
m.frame(1);t.mark();
assert.equal(m.storeAt[512],2);
m.frame(2);assert(m.halted);
t.open();t.seek(2,true);
assert.equal(m.a,5);assert.equal(m.storeAt[512],1);assert(!m.halted);
t.seek(t.tip);assert(m.halted);assert.equal(m.sound,5);
console.log("PASS rewind, frame ring wrap, all "+front.length+" PUT origins, "+writers+" RAM writers, mid-frame branch and HALT");
