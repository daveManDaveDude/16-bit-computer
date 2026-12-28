// Exercise the actual offline bundle with a deterministic animation clock.
// No external page, DOM library, USB access or network access is needed.
"use strict";
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const html=fs.readFileSync("build/d16/D16.html","utf8");
let image,callback,time=1000,starts=0,waveforms=0,tiles=0;
const ctx={
    createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),
    putImageData(frame){image=new Uint32Array(frame.data.buffer).slice();},
    fillRect(){tiles++;},strokeRect(){}
};
class Element {
    constructor(){this.style={};this.listeners={};}
    addEventListener(type,fn){this.listeners[type]=fn;}
    emit(type,e){this.listeners[type](e);}
    getContext(){return ctx;}
    setAttribute(a,b){this[a]=b;}
    scrollIntoView(){}
    blur(){}
    querySelector(name){assert.equal(name,"span");return this;}
    showModal(){this.open=true;}
    close(){this.open=false;}
    requestPointerLock(){doc.pointerLockElement=this;doc.emit("pointerlockchange");}
    requestFullscreen(){doc.fullscreenElement=this;}
}
class AudioContext {
    constructor(){this.state="running";}
    createBufferSource(){return {start(){starts++;},stop(){},connect(){}};}
    createBuffer(ch,n,rate){
        assert.equal(ch,1);
        assert.equal(rate,11025);
        assert(n>0);
        waveforms++;
        const samples=new Float32Array(n);
        return {getChannelData:()=>samples};
    }
}
const el=new Map([...html.matchAll(/\bid="(\w+)"/g)].map(m=>[m[1],new Element()]));
function $(id){assert(el.has(id),"missing control "+id);return el.get(id);}
const doc=new Element(),win=new Element();
doc.getElementById=$;
doc.exitPointerLock=()=>{doc.pointerLockElement=null;doc.emit("pointerlockchange");};
doc.exitFullscreen=()=>{doc.fullscreenElement=null;};
win.AudioContext=AudioContext;
// Freeze the time within one animation callback so gate slices always
// reach their 2,048-instruction budget, independent of the host speed.
const context=vm.createContext({window:win,document:doc,atob,AudioContext,performance:{now:()=>time},
    requestAnimationFrame:fn=>callback=fn});
for(const script of html.matchAll(/<script>([\s\S]*?)<\/script>/g))vm.runInContext(script[1],context);
const click=name=>$(name).onclick();
const tick=()=>callback(time+=50);
function tap(code){
    const e={code,preventDefault(){},target:$("play")};
    win.emit("keydown",e);
    win.emit("keyup",e);
}
function field(pattern){return $("signals").textContent.match(pattern)[1];}
function number(){return +field(/Frame (\d+)/);}
function pos(){return field(/Player +X +(.+) +Angle/);}
function pc(){return field(/PC \$(\w+)/);}
const initial=image;
assert.equal($("map").textContent,"Hangar");
assert(new Set(image).size>32);
const fast=require("./machine")();
fast.run();
assert.deepEqual(initial,fast.gpu.rgb);
tick();
click("inspect");
assert(tiles>=5175);
const first=number();
click("circuit");
assert(!$("speednote").hidden);
assert.equal($("circuit")["aria-pressed"],"true");
vm.runInContext('globalThis.resumeISA=G16.Computer.prototype.step; G16.Computer.prototype.step=()=>{throw Error("ISA in gate mode");}',context);
tap("KeyW");tick();
assert.equal(number(),first); // Part way through the frame
assert.match($("timing").textContent,/At PC/);
click("stop");click("single");
assert(!$("delay").hidden);
click("step");
for(let n=0;n<32 && number()===first;n++)tick();
assert.equal(number(),first+1);
assert(!$("paused").hidden);
fast.run(1);assert.deepEqual(image,fast.gpu.rgb);
tick();assert.equal(number(),first+1);
click("stop");tap("KeyD");tick(); // Begin with gates, finish at full speed
assert.equal(number(),first+1);
click("circuit");
assert($("speednote").hidden);
vm.runInContext('G16.Computer.prototype.step=resumeISA;',context);
tick();
assert.equal(number(),first+2);
fast.run(32);assert.deepEqual(image,fast.gpu.rgb);
const origin=pos();
tap("KeyW");tick();
assert.notEqual(pos(),origin);
tap("F6");tick();
const saved=pos();
tap("KeyW");tick();
assert.notEqual(pos(),saved);
tap("F9");tick();assert.equal(pos(),saved);
const shots=starts;
tap("ControlLeft");tick();assert(starts>shots);
tap("KeyP");tick();assert.match($("hint").textContent,/select/);
tick();tap("KeyP");tick();
click("help");const fixed=number();tick();assert.equal(number(),fixed);
click("close");
click("full");assert.equal(doc.fullscreenElement,$("screen"));click("full");
tap("F1");doc.emit("mousemove",{movementX:50});tick();
assert.match($("hint").textContent,/captured/);
doc.exitPointerLock();
click("stop");
let before=number(),previous=pc();
tick();assert.equal(number(),before);
click("single");
assert.notEqual(pc(),previous);assert.equal(number(),before);
assert.equal($("delay").hidden,false);
assert(+$("delay").max>0);
$("delay").value=0;$("delay").oninput();
assert.match($("timing").textContent,/Before/);
click("single");click("step");
assert.equal(number(),before+1);assert($("delay").hidden);
click("stop");click("sound");tick();
assert.equal($("sound")["aria-pressed"],"false");
click("sound");tick();
assert.equal($("sound")["aria-pressed"],"true");
const own=image.slice(),frame=number();
click("demo");assert.equal($("demo")["aria-pressed"],"true");
click("single");click("single");click("step");
assert.match($("hint").textContent,/2 of 603/);
click("stop");
for(let i=2;i<603;i++)tick();
assert.equal($("map").textContent,"Nuclear Plant");
assert.match($("hint").textContent,/603 of 603/);
tick();
assert.equal($("demo")["aria-pressed"],"false");
assert.equal(number(),frame);
assert.deepEqual(image,own);
assert(waveforms>=5);
click("demo");tick();click("demo");
assert.deepEqual(image,own);
$("recording").value="episode";click("demo");tick();
assert.match($("hint").textContent,/2 of 11088/);
tap("Space");tick();assert.equal(number(),2);
tap("Space");tick();assert.equal(number(),3);
if(process.argv.includes("--episode")){
    for(let i=3;i<11088;i++)tick();
    assert.equal($("map").textContent,"Phobos Anomaly");
    assert.equal($("paused").hidden,false);
    tick();assert.equal(number(),11088);
}
click("demo");
assert.deepEqual(image,own);
click("inspect");
assert($("inspector").hidden);
console.log("PASS. Offline frame, NAND run and handoff, movement, F6/F9, sound, pause, mouse, scope, timing,",
    process.argv.includes("--episode")?"603 and 11088":"603","recorded inputs and exact return.");
