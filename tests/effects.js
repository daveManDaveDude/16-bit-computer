// Emit numerical samples from the exact renderer bundled into Genesis.
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs");
require("../web/machine.js");
require("../web/effects.js");
const fx=Array.from({length:8},(_,k)=>G16.effectPCM(k+1,true));
const hex=(n,d=4)=>(n&65535).toString(16).padStart(d,"0");
assert.equal(G16.effectPCM(0),null);
assert.equal(G16.effectPCM(9),null);
for(const [k,voice] of fx.entries()){
    assert.equal(voice.rate,48000);
    for(const side of [voice.left,voice.right]) {
        assert.equal(side[0],0);
        assert.equal(side.at(-1),0);
        const peak=Math.max(...side.map(Math.abs));
        assert(peak>300&&peak<=4080,"level "+peak+" in voice "+(k+1));
    }
}
// Check the complete set of single-voice PCM outputs and every slot
// update with the bit-sliced NAND implementation, including the tail.
const voices=Buffer.alloc(fx.reduce((total,pcm)=>total+pcm.length*32,0));
let offset=0;
for(const pcm of fx){
    for(let t=0;t<pcm.length;t++){
        const current=G16.voicePins(pcm,t),next=G16.voicePins(pcm,t+1);
        voices.writeUInt16LE(current.slot,offset);
        voices.writeUInt16LE(t,offset+2);
        for(const [j,p] of [current,next].entries()){
            const base=offset+4+j*12;
            voices.writeUInt32LE(p.phase,base);
            voices.writeUInt32LE(p.pitch,base+4);
            voices.writeUInt16LE(p.noise,base+8);
            voices.writeUInt16LE(p.pole,base+10);
        }
        voices.writeInt16LE(pcm.left[t],offset+28);
        voices.writeInt16LE(pcm.right[t],offset+30);
        offset+=32;
    }
}
fs.writeFileSync("build/voices.bin",voices);
function sequence(count,inputs) {
    const start=Array(8).fill(-1e9),rows=[];
    for(let i=0;i<count;i++){
        const mask=inputs(i);
        let l=0,r=0;
        for(let k=0;k<8;k++){
            if(mask>>k&1)start[k]=i;
            const t=i-start[k];
            l+=fx[k].left[t]||0;
            r+=fx[k].right[t]||0;
        }
        assert(Math.abs(l)<32768&&Math.abs(r)<32768);
        rows.push(hex(mask,2)+hex(l)+hex(r));
    }
    return rows.join("\n")+"\n";
}
const hits=new Map([[0,1],[97,2],[233,4],[299,8],[365,16],[481,32],[500,64],[801,128],
                    [997,255],[1105,1],[1300,4],[1602,3],[2800,18],[3000,64]]);
fs.writeFileSync("build/effects.hex",sequence(35000,i=>hits.get(i)||0));
// The link bench drives the oscillator side before the first sample of a
// line, including two writes separated by just three oscillator clocks.
const serial=new Map();
let index=0;
for(let i=0;i<2250;i++){
    const y=(i+720)%750;
    if(y===720)serial.set(index,5);
    if(y===0)serial.set(index,32);
    if(y===250)serial.set(index,64);
    if(y===600)serial.set(index,8);
    index+=i%15===0?2:1;
}
assert.equal(index,2400);
fs.writeFileSync("build/av-pcm.hex",sequence(index,i=>serial.get(i)||0));
console.log("PASS eight PCM voices, deterministic overlap and retrigger fixtures");
