// Run the local page and its real event handlers with a deterministic clock.
// No DOM dependency, USB, PC game engine, or persistent browser data.
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const base="build/dock/";
let pixels,next,t=100,frames=0,started=0,silenced=0;
class Target {
    constructor(){this.listeners={};}
    addEventListener(k,fn,cap){
        const list=this.listeners[k]??=[];
        if(cap===true)list.unshift(fn);else list.push(fn);
    }
    emit(k,args={}){
        let stop=false;
        const e={...args,preventDefault(){},stopImmediatePropagation(){stop=true;}};
        for(const fn of this.listeners[k]||[]){fn(e);if(stop)return;}
        this["on"+k]?.(e);
        return e;
    }
}
const w=new Target(),d=new Target(),canvas=new Target(),output={},files=new Map();
canvas.getContext=()=>({
    createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),
    putImageData:x=>{frames++;pixels=new Uint32Array(x.data.buffer);}
});
canvas.getBoundingClientRect=()=>({top:0,left:0,width:1280,height:720});
canvas.focus=canvas.setPointerCapture=()=>{};
canvas.requestPointerLock=()=>{d.pointerLockElement=canvas;d.emit("pointerlockchange");};
d.exitPointerLock=()=>{d.pointerLockElement=null;d.emit("pointerlockchange");};
d.querySelector=name=>({canvas,output})[name];
w.AudioContext=class {
    constructor(){this.state="running";}
    createBuffer(n,len,rate){
        assert.equal(n,1);assert.equal(rate,11025);assert(len);
        return {getChannelData:()=>new Float32Array(len)};
    }
    createBufferSource(){return {start(){started++;},stop(){silenced++;},connect(){}};}
};
Object.assign(w,{window:w,document:d,location:{hash:""},atob,
    localStorage:{getItem:k=>files.get(k)??null,setItem:(k,v)=>files.set(k,v)},
    requestAnimationFrame:f=>{next=f;},clearTimeout(){},setTimeout(){}});
const ctx=vm.createContext(w),html=fs.readFileSync(base+"Beacon-D16.html","utf8");
const [script]=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
vm.runInContext(script,ctx,{displayErrors:false});
let b;
const advance=w.G16.Resident.prototype.advance;
w.G16.Resident.prototype.advance=function(...args){b=this;return advance.apply(this,args);};
function tick(n=1){while(n--)next(t+=55);}
function until(fn){
    for(let n=0;n<256;n++){if(fn())return;tick();}
    assert.fail("Timeout in mode "+b.mode+" at "+b.cpu.pc+" "+output.textContent);
}
function key(code,key=code,ctrlKey=false){
    w.emit("keydown",{code,key,ctrlKey});
    w.emit("keyup",{code,key,ctrlKey});
}
function click(clientX=400,clientY=300){
    const e={clientX,clientY,button:0,pointerId:1};
    canvas.emit("pointerdown",e);
    if(d.pointerLockElement===canvas)w.emit("pointerup",e);else canvas.emit("pointerup",e);
}
function home(){
    until(()=>!b.mode&&b.cpu.ticks>=2);
    assert(!d.pointerLockElement);
    assert(!b.cartridge);
}
function compile(){
    key("F5");until(()=>b.mode===1);home();
    assert.equal(b.value("result"),2026);
}
function frame(n){
    const initial=frames;
    until(()=>frames>initial&&b.cartridge&&b.cpu.ticks===n+1);
    const buf=fs.readFileSync(base+"f"+n+".rgba");
    for(let y=0;y<720;y++)for(let x=0;x<1280;x++)
        if(pixels[y*1280+x]!==buf.readUInt32LE(4*((y>>2)*320+(x>>2))))
            assert.fail("Different rendered pixel on frame "+n+" at "+x+","+y);
    assert.deepEqual(Buffer.from(b.cpu.ram.buffer),fs.readFileSync(base+"f"+n+".ram"));
}
tick(3);home();
const cpu=b.cpu,ram=b.ram;
click(120,175);tick(5);compile();
click(206,674);tick(3);
const initial=b.editorValue("length");
key("KeyX","X");tick(3);
key("KeyA","a",true);tick(3);key("KeyX","x",true);tick(3);
assert.equal(b.editorValue("length"),0);
key("KeyZ","z",true);tick(3);
const edited=Buffer.from(b.document().bytes);
assert.equal(edited.length,initial+1);
const code=ram.slice(0x280000,0x2a0000);
click(1110,673);frame(0);
assert.equal(b.cpu,cpu);assert.equal(b.cartridge.cpu,cpu);assert.equal(b.ram,ram);
assert.equal(b.cartridge.gpu.bytes.buffer,ram.buffer);
assert.equal(b.editorValue("length"),initial+1);
assert.equal(w.emit("beforeunload").returnValue,true);
click();assert.equal(d.pointerLockElement,canvas);
key("Escape");assert(!d.pointerLockElement);
key("F1");assert.equal(d.pointerLockElement,canvas);
click();d.emit("mousemove",{movementX:17});frame(1);
assert(started>0);
key("KeyW","w");d.emit("mousemove",{movementX:19});frame(2);
frame(3);key("F6");frame(4);key("Tab");frame(5);key("F9");frame(6);
key("KeyP","p");frame(7);frame(8);key("ArrowUp");frame(9);frame(10);
key("Enter");home();
assert(silenced>0);
assert.deepEqual(Buffer.from(b.document().bytes),edited);
assert.deepEqual(ram.slice(0x280000,0x2a0000),code);
assert.equal(b.loads,1);
console.log("PASS single CPU and SDRAM, 11 scaled frames, mouse, sound, checkpoint, menu return");
// F2 is a persistent Beacon preference. Returning from the game must
// preserve the setting without synthesising an extra keyboard shortcut.
const regular=b.settings;
assert.equal(regular&32,0);
assert.equal(b.editorValue("magnify"),0);
key("F2");tick(3);
assert.equal(b.settings,regular|32);
assert.equal(b.editorValue("magnify"),1);
key("F4");frame(0);assert.equal(b.loads,1);
key("F12");home();tick(3);
assert.equal(b.settings,regular|32);
assert.equal(b.editorValue("magnify"),1);
key("F2");tick(3);
assert.equal(b.settings,regular);
assert.equal(b.editorValue("magnify"),0);
console.log("PASS editor size across F4 and F12, restored original size with F2");
assert.deepEqual(Buffer.from(b.document().bytes),edited);
key("KeyS","s",true);tick(5);
until(()=>!b.editorValue("changed"));
const saved=JSON.parse(files.get("genesis16.beacon2.resident")).find(([name])=>name==="Sum.gl");
assert.equal(saved[1],edited.toString("ascii"));
assert(!files.has("genesis16.beacon2.disc"));
key("KeyZ","z",true);tick(4);
assert.equal(b.editorValue("length"),initial);
compile();key("F4");frame(0);assert.equal(b.loads,2);
key("F8");home();
assert.equal(b.settings,regular);
assert.equal(b.cpu,cpu);assert.equal(b.ram,ram);
console.log("PASS warm F4, F12, isolated save, undo, recompile, cold F4 and F8");
