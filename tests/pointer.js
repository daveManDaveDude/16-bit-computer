/* Only KEYS and INPUT reach the unmodified game ROM, including for clicks. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
require("../web/machine.js");
require("../web/rewind.js");
require("../web/pointer.js");
const cart=require("../build/game.json"),net=require("../build/fabric.json");
const mouse=new G16.Pointer(), bus={};
for(let y=0;y<180;y++)for(let x=0;x<320;x++){
    bus.aux=0xaa;bus.keys=6;
    mouse.move(x+.95,y+.1);
    mouse.sample(bus);
    assert.equal(((bus.aux&0xff00)|(bus.keys>>8)),1+y*320+x);
    assert.equal(bus.aux&255,170);
    assert.equal(bus.keys&255,6);
}
mouse.clear();
const cpu=new G16.RecordedComputer(cart,net),tape=new G16.Rewind(cpu,10);
const val=k=>cpu.ram[cart.symbols[k][0]];
const pictures={};
let peak=0,cost=0;
function frame(key=0,ascii=0){
    if(ascii)cpu.aux=(cpu.aux^128)&128|ascii;
    cpu.keys=key;
    mouse.sample(cpu);
    tape.current.aux=cpu.aux;
    let words=0,step=cpu.steps,t=cpu.ticks;
    while(t===cpu.ticks){
        if(cpu.rom[cpu.pc]===14)words++;
        cpu.step();
        assert(!cpu.halted&&cpu.steps-step<150000);
    }
    assert.equal(words,cpu.front.length);
    assert(words<=510);
    peak=Math.max(peak,words/2);
    cost=Math.max(cost,cpu.lastSteps);
    tape.mark();
}
function click(x,y,n=0){
    mouse.move(x,y);
    mouse.button(n,true);
    // Both edges may arrive between game refreshes.
    mouse.button(n,false);
    frame();frame();
}
function text(s){
    for(const ch of s){
        mouse.move((cpu.ticks*27)%320,(cpu.ticks*17)%180);
        frame(0,ch.charCodeAt(0));
        mouse.move(209,154);frame(); // motion alone must never type a second copy
    }
}
function task(n){assert.equal(val("task"),n,"wrong application on frame "+cpu.ticks);}
function save(name){pictures[name]=[cpu.mode,cpu.front];}
frame();task(0);
mouse.move(319,179);frame();
assert.equal(val("mx"),319);assert.equal(val("my"),179);
click(156,168);task(2);
mouse.move(90,80);frame();assert.equal(val("choice"),1);
frame(2);frame();assert.equal(val("choice"),2,"a parked mouse must not override the keyboard");
click(90,80);task(3);
click(198,112);task(2);
click(90,101);task(4);
mouse.wheel(10);frame();frame();assert.equal(val("address"),8);
click(98,82);assert.equal(val("address"),0);
click(155,155);task(2);
mouse.move(137,117);frame();assert.equal(val("choice"),3);
save("pointer");
// A pointer change after the click must not move its hot spot.
mouse.button(0,true);mouse.button(0,false);mouse.move(100,60);
frame();frame();task(5);
click(24,117);assert(val("ip"));
click(24,117);assert.equal(val("ip"),0);
click(161,117);assert.equal(val("page"),50);
click(88,116);assert.equal(val("page"),10);
text("NEW\r10 LET A=1000\r20 PRINT A*2+26\r30 END");
click(288,140);assert.equal(val("cursor"),0);
click(19,115);
for(let i=0;i<10;i++)frame();
assert.equal(val("result"),2026);assert.equal(val("fault"),0);
mouse.move(246,119);frame();save("calculation");
tape.open();
const last=cpu.front.length-2,at=tape.origin(last>>1,false);
tape.seek(at);assert.equal(cpu.a,39<<9|246);
tape.seek(tape.tip);tape.commit();
for(let i=1;i<=5;i++)text(i+"A".repeat(26)+"\r");
text("A".repeat(27));
for(let i=0;i<64;i++)frame();
assert.equal(val("cursor"),27);
click(40,164);task(2);
click(70,135);task(0);
mouse.move(85,86);mouse.button(0,true);frame();task(1);
for(let i=0;i<100;i++)frame();
assert(Math.abs(val("pilot")-85)<=1);
mouse.button(0,false);frame();click(0,0,2);task(2);
assert.equal(val("mx"),0);assert.equal(val("my"),0);
assert.equal(val("saved"),1);click(61,61);task(1);
fs.writeFileSync("build/pointer.json",JSON.stringify(pictures));
console.log("PASS all 57,600 positions, Beacon mouse, Orbit, rewind, steering and resume",
            {frames:cpu.ticks,peak,cost});
