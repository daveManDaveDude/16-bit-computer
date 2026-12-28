"use strict";
(() => {
const canvas=document.querySelector("canvas"),status=document.querySelector("output");
const ctx=canvas.getContext("2d",{alpha:false});
const image=ctx.createImageData(1280,720),words=new Uint32Array(image.data.buffer);
const discName=/^#[a-z0-9_-]{1,32}$/i.test(location.hash)?location.hash.slice(1):"";
if(discName)document.title+=" · "+discName;
let noticeId;
function tell(s,permanent=false){
    clearTimeout(noticeId);status.textContent=s;
    if(!permanent)noticeId=setTimeout(()=>{status.textContent="";},5200);
}
const drive=new G16.BeaconVolume(BEACON.files,discName,()=>localStorage,tell);
const create=()=>new (G16.Resident||G16.Beacon)(BEACON,FABRIC,drive);
let b=create();
const display=new G16.BeaconDisplay(BEACON);
const queue=[],held=new Map(),wheel=[],edges=[];
let point,pressed=0,releaseAfter=0,pending=0,ready=true,next=0;
let audio;
const sounds=new Map(),voices=new Map();
function soundOn(){
    if(!window.AudioContext)return;
    if(!audio)audio=new AudioContext();
    if(audio.state==="suspended")audio.resume();
}
function playSound(id){
    if(!audio||id<1||id>8)return;
    if(!sounds.has(id)){
        const pcm=G16.effectPCM(id);
        const buffer=audio.createBuffer(2,pcm.length,pcm.rate);
        for(const [ch,src] of [pcm.left,pcm.right].entries()){
            const dest=buffer.getChannelData(ch);
            for(let i=0;i<pcm.length;i++)dest[i]=src[i]/32768;
        }
        sounds.set(id,buffer);
    }
    voices.get(id)?.stop();
    const source=audio.createBufferSource();
    source.buffer=sounds.get(id);
    source.connect(audio.destination);
    voices.set(id,source);
    source.start();
}
b.sound=playSound;
function exportText(){
    const {name,bytes}=b.document();
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob([bytes],{type:"text/plain"}));
    link.download=name;link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),3000);
}
const edit={ArrowLeft:1,ArrowRight:2,ArrowUp:3,ArrowDown:4,PageUp:5,PageDown:6,Home:7,
    Backspace:8,Tab:9,End:11,F5:12,Enter:13,F6:18,F1:20,F2:25,F3:28,Escape:27,Delete:127};
const slot=G16.dockInput?.(canvas,soundOn,tell,()=>audio);
if(slot)edit.F4=slot.launchKey;
const ctrl={f:10,g:29,n:14,o:15,a:16,c:17,s:19,y:21,v:22,w:23,x:24,z:26};
const play={ArrowLeft:1,ArrowUp:1,ArrowRight:2,ArrowDown:2,a:1,d:2," ":4,Enter:4,
    z:4,x:8,Shift:8,p:16,Escape:32};
function dropInput(){
    point=null;
    pending=pressed=releaseAfter=0;
    queue.length=wheel.length=edges.length=0;
    held.clear();
}
function resetTask(){
    dropInput();b.stop();slot?.switchTo(b);ready=true;
}
window.addEventListener("keydown",e=>{
    if(e.altKey||e.key==="F11")return;
    const k=e.key,mod=e.ctrlKey||e.metaKey,low=k.toLowerCase();
    if(k==="F12"||k==="F8"){
        e.preventDefault();
        if(!e.repeat)resetTask();
        return;
    }
    if(mod&&e.shiftKey&&low==="s"){e.preventDefault();if(!e.repeat)exportText();return;}
    const v=mod?(e.shiftKey&&low==="z"?21:ctrl[low]):(edit[k]||(k.length===1&&k>=" "&&k<="~"?k.charCodeAt(0):0));
    const mask=!mod&&(play[k]||play[low]);
    if(!v&&!mask)return;
    e.preventDefault();soundOn();
    if(e.repeat&&(mod&&!["y","z"].includes(low)||/^F\d+$/.test(k)))return;
    if(mask){
        held.set(e.code,mask);
        if(!e.repeat)pending|=mask<<8;
    }
    if(v&&queue.length<64)queue.push(v|(e.shiftKey?128:0));
});
window.addEventListener("keyup",e=>held.delete(e.code));
window.addEventListener("blur",dropInput);
window.addEventListener("beforeunload",e=>{
    if(b.editorValue("changed")){
        e.preventDefault();
        e.returnValue=true;
    }
});
window.addEventListener("hashchange",()=>{
    if(b.editorValue("changed")||b.mode||!ready){
        history.replaceState(null,"",location.href.split("#")[0]+(discName?"#"+discName:""));
        tell("Save your work and stop the program before switching discs.");
    }else location.reload();
});
window.addEventListener("dragover",e=>{e.preventDefault();e.dataTransfer.dropEffect="copy";});
window.addEventListener("drop",async e=>{
    e.preventDefault();
    try{
        const files=Array.from(e.dataTransfer.files);
        if(files.length>8||files.some(f=>f.size>8671))throw Error("Drop up to eight short text files.");
        const copies=await Promise.all(files.map(async f=>[f.name,await f.text()]));
        if(!ready||queue.length||edges.length)throw Error("Wait for the desktop to finish, then drop the files again.");
        if(drive.add(b,copies)){
            dropInput();
            b=create();
            b.sound=playSound;
            display.reset=true;
            tell("Mounted the imported copies. The originals stay on your PC.");
        }
    }catch(error){tell(error.message);}
});
function aim(e){
    const r=canvas.getBoundingClientRect();
    point=[Math.min(1279,Math.max(0,Math.floor((e.clientX-r.left)*1280/r.width))),
           Math.min(719,Math.max(0,Math.floor((e.clientY-r.top)*720/r.height)))];
}
canvas.onpointermove=aim;
function transition(e,down){
    aim(e);
    const m=[128,8,32][e.button]||0;
    if(!m)return;
    pressed=down?pressed|m:pressed&~m;
    if(!b.mode){
        // Preserve quick clicks through long repaints, just as the UART
        // receiver does. The current held state follows the queued edges.
        if(edges.length<8)edges.push([point,pressed]);
    }else if(down)pending|=m;
}
canvas.onpointerdown=e=>{
    e.preventDefault();canvas.focus();soundOn();canvas.setPointerCapture(e.pointerId);
    transition(e,true);
};
canvas.onpointerup=e=>transition(e,false);
canvas.onpointercancel=dropInput;
canvas.onpointerleave=()=>{if(!pressed)point=null;};
canvas.oncontextmenu=e=>e.preventDefault();
canvas.addEventListener("wheel",e=>{
    e.preventDefault();
    if(wheel.length<12)wheel.push(e.deltaY<0?1:2);
},{passive:false});
function input(){
    const edge=edges.shift();
    let mask=edge?edge[1]:pressed|pending;
    for(const v of held.values())mask|=v<<8;
    if(!edge&&wheel.length&&!releaseAfter){mask|=wheel.shift();releaseAfter=2;}
    if(releaseAfter)releaseAfter--;
    const [x,y]=edge?edge[0]:point||[65535,65535];
    pending=0;
    const t=new Date();
    b.clock=t.getHours()*256+t.getMinutes();
    const game=b.mode>=2&&!(b.cpu.output&256);
    b.snapshot(x,y,(mask&255)|(game?mask>>8:0),edge?0:queue.shift()||0);
}
function tick(t){
    if(t<next-1){requestAnimationFrame(tick);return;}
    next=Math.max(t,next)+(b.cartridge?50:1000/60);
    try{
        if(ready){
            if(b.cartridge)slot.input(b);
            else input();
        }
        const mode=b.mode;
        ready=b.advance();
        if(b.mode!==mode){
            dropInput();
            slot?.switchTo(b);
        }
        if(ready){
            if(b.cartridge)slot.sounds(b);
            drive.preferences(b.settings);
            words.set(display.render(b));ctx.putImageData(image,0,0);
        }
    }catch(error){
        if(b.mode){resetTask();tell("Program stopped. "+error.message);}
        else{tell("Beacon stopped. "+error.message,true);throw error;}
    }
    requestAnimationFrame(tick);
}
canvas.focus();
requestAnimationFrame(tick);
})();
