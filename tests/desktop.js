/* Black-box foreground and keyboard regression. Only KEYS and INPUT are driven. */
"use strict";
const assert=require("node:assert/strict");
require("../web/machine.js");
const cart=require("../build/game.json"),net=require("../build/fabric.json");
const {witness}=require("./gameplay");
const m=new G16.Computer(cart,net),display=new G16.Display(cart.art);
const sym=(name,i=0)=>m.ram[cart.symbols[name][0]+i];
let peak=0,maxCost=0;
const trace=[],gallery={};
function frame(k=0,ch=0) {
    if(ch)m.aux=((m.aux^128)&128)|ch;
    const old=m.ticks;
    let writes=0;
    m.keys=k;
    while(m.ticks===old) {
        if(m.rom[m.pc]===14)writes++;
        m.step();
        if(m.halted||m.steps-m.start>150000)throw Error("G16 exceeded frame budget");
    }
    assert.equal(m.sp,0);assert.equal(m.rp,1);
    assert.equal(writes,m.front.length,"object overflow in task "+sym("task"));
    assert.equal(writes&1,0);
    peak=Math.max(peak,writes/2);
    maxCost=Math.max(maxCost,m.lastSteps);
    trace.push({...witness(m,display,k),ch});
}
function press(k){frame(k);frame();}
function gesture(){frame(65);frame(67);frame(66);frame();}
function text(s){for(const c of s)frame(0,c.charCodeAt(0));}
function task(n){assert.equal(sym("task"),n,"task at frame "+m.ticks);}
frame();
press(65);task(1);assert.equal(sym("auto"),1);
for(let i=0;i<65;i++)frame(67);
assert.equal(sym("paused"),1);
for(let i=65;i<145;i++)frame(67);
frame(66);frame();task(2);
assert.equal(sym("choice"),0);
gesture();task(1);assert.equal(sym("paused"),0);
press(32);task(2);
gallery.beacon=[m.mode,m.front];
press(66);gesture();task(3);
gallery.guide=[m.mode,m.front];
gesture();task(2);
press(66);gesture();task(4);
gallery.memory=[m.mode,m.front];
press(65);assert.equal(sym("address"),4088);
press(66);assert.equal(sym("address"),0);
gesture();task(2);
press(66);gesture();task(5);
gesture();assert(sym("ip"));
for(let i=0;i<24;i++)frame();
assert(sym("gx")>0);
gallery.orbit=[m.mode,m.front];
gesture();assert(!sym("ip"));
press(2);assert.equal(sym("page"),50);
press(1);assert.equal(sym("page"),10);
text("NEW\r10 LET A=3\r20 LET A=A+4\r30 IF A<19 THEN 20\r40 PRINT A*2\r50 END\rRUN\r");
for(let i=0;i<15;i++)frame();
assert.equal(sym("result"),38);
assert.equal(sym("fault"),0);
assert.equal(sym("ip"),0);
text("NEWTON\r");
assert(sym("fault"));
text("RUN\r");
for(let i=0;i<15;i++)frame();
assert.equal(sym("result"),38);
text("NEW\r1 PRINT 44/0\rRUN\r");frame();
assert.equal(sym("fault"),1);
text("NEW\r9 PRINT 65536\rRUN\r");frame();
assert.equal(sym("fault"),9);
text("NEW\r2 PRINT 65535\r7 WAIT 4\r9 SHIP 5,2,4\r10 END\rRUN\r");
for(let i=0;i<12;i++)frame();
assert.equal(sym("result"),65535);
assert.equal(sym("picture"),5);
assert.equal(sym("fault"),0);
text("2\r");
assert.equal(sym("listing",2*28),0);
for(let i=1;i<=5;i++)text(i+"A".repeat(26)+"\r");
text("A".repeat(27));
press(32);task(2);
press(2);press(4);task(0);
assert(peak<=255);
require("node:fs").writeFileSync("build/desktop.json",JSON.stringify(trace));
require("node:fs").writeFileSync("build/apps.json",JSON.stringify(gallery));
console.log("PASS board gestures, suspended game, all Beacon apps and Orbit BASIC",
            {frames:m.ticks,peak,maxCost});
