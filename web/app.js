"use strict";
(() => {
const $=id=>document.getElementById(id);
const icons={
    rewind:"M3 3v6h6 M3 9a9 9 0 1 1 1 8 M12 7v5l4 2",
    edit:"M14 5l5 5M4 20l5-1L21 7l-5-5L4 14z M13 20h8",
    monitor:"M3 4h18v13H3z M8 21h8 M12 17v4",
    logic:"M5 5h6a7 7 0 0 1 0 14H5z M1 9h4 M1 15h4 M18 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
    wave:"M2 18h5V6h10v12h5",
    code:"m8 6-6 6 6 6m8-12 6 6-6 6M14 4l-4 16",
    grid:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    help:"M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 5 2c-1 1-2 1-2 3 M12 17v.2",
    play:"m6 4 13 8-13 8z",pause:"M6 5h4v14H6z M14 5h4v14h-4z",
    step:"m5 5 10 7-10 7z M19 5v14",frame:"M3 5h14v14H3z M21 5v14 M8 9l5 3-5 3z",
    reset:"M3 4v6h6 M3 10a9 9 0 1 1 1 7",back:"m10 5-7 7 7 7M4 12h17",
    full:"M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6",
    unfull:"M9 3v6H3 M15 3v6h6 M3 15h6v6 M21 15h-6v6",
    expand:"M9 5h10v10 M19 5 5 19 M5 9v10h10",
    off:"M3 9h4l5-5v16l-5-5H3z M16 9l6 6m0-6-6 6",
    on:"M3 9h4l5-5v16l-5-5H3z M16 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14",
    cpu:"M5 5h14v14H5z M9 9h6v6H9z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3",
    ram:"M2 6h20v11H2z M6 10v3m4-3v3m4-3v3m4-3v3 M5 17v3m5-3v3m4-3v3m5-3v3",
    rom:"M4 3h12l4 4v14H4z M8 3v7h8V3 M8 15v3m4-3v3m4-3v3",
    keys:"M2 5h20v14H2z M6 9h.5m3 0h.5m3 0h.5m3 0h.5M6 12h.5m3 0h.5m3 0h.5m3 0h.5M8 15h8",
    sound:"M2 12h3l3-8 5 16 3-11 2 6 2-3h2",
    plus:"M4 12h16 M12 4v16",minus:"M4 12h16",cross:"M5 5l14 14M19 5 5 19"
};
const icon=name=>'<svg aria-hidden="true" class="icon" viewBox="0 0 24 24"><path d="'+icons[name]+'"/></svg>';
for(const el of document.querySelectorAll("[data-icon]"))el.insertAdjacentHTML("afterbegin",icon(el.dataset.icon));
const {hex,disasm,signed,RecordedComputer,Display}=G16;
const original=window.CARTRIDGE, cart={...original,title:"Sundiver"};
const cpu=new RecordedComputer(cart,window.FABRIC), video=new Display(cart.art);
const tape=new G16.Rewind(cpu);
const flight=Uint8Array.from(window.FLIGHT||"",digit=>parseInt(digit,16));
let watching=false,fresh=true;
const ctx=$("screen").getContext("2d",{alpha:false});
const img=ctx.createImageData(320,180);
const pixels=new Uint32Array(img.data.buffer);
let tab="machine",part=2,running=true,accurate=false,timed=false,speed=1,steppingFrame=false;
let lastPaint=null, count=0, keys=0, pending=0, holdTimer, lastClock=0, clock=0, measure=0, frames=0;
let gateBudget=0, pulse=0, soundEnabled=false, audio=null, follow=true;
const history=Array(70).fill(0), breaks=new Set();
const escape=s=>String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
function bits(value,width=16,select=-1,clickable=false) {
    let s="";
    for(let top=width-1;top>=0;top-=16) {
        s+='<div class="bitrow">';
        for(let i=top;i>=Math.max(0,top-15);i--) {
            const tag=clickable?"button":"i",b=Math.floor(value/2**i)&1;
            s+='<'+tag+' data-bit="'+i+'" title="Bit '+i+'" class="bit '+(b?"one ":"")+(select===i?"focus":"")+'">'+b+'</'+tag+'>';
        }
        s+='</div>';
    }
    return s;
}
const probes=new G16.Probes(cpu,video,cart.art);
const logic=new LogicView(cpu,probes,v=>setRun(!v),bits);
let skipBreak=false,resumeStudio=false,inspecting=false;
// Let a pointer reach its click target before replacing live readouts.
document.addEventListener("pointerdown",e=>{
    inspecting=!!e.target.closest("#readout,#watch,#words,#bits,#gateInfo,#sourceLines,#assemblyLines,#findPulse,#pulse,#delay");
});
for(const name of ["pointerup","pointercancel","blur"])
    window.addEventListener(name,()=>{inspecting=false;});
const inputQueue=[];
const pointer=new G16.Pointer();
const hasPointer=()=>cart.symbols.pointer&&cart.symbols.task;
function nextCharacter() {
    if(!(cpu.output&256))inputQueue.length=0;
    else if(inputQueue.length)cpu.aux=((cpu.aux^128)&128)|inputQueue.shift();
}
function enqueue(text) {
    for(const c of text.toUpperCase().replace(/\r\n?|\n/g,"\r")){
        const n=c.charCodeAt(0);
        if(inputQueue.length<4096 && (n===8||n===13||n>=32&&n<=95))inputQueue.push(n);
    }
}
$("screen").addEventListener("paste",e=>{
    if(cpu.output&256){e.preventDefault();enqueue(e.clipboardData.getData("text/plain"));}
});
function toast(text) {
    clearTimeout(holdTimer);
    $("toast").textContent=text;$("toast").classList.add("show");
    holdTimer=setTimeout(()=>$("toast").classList.remove("show"),2400);
}
function flightButton() {
    const b=$("flight");
    b.hidden=!flight.length||cart.rom!==original.rom||tape.opened||(!fresh&&!watching);
    if(!b.hidden) {
        b.innerHTML=icon("play")+(watching?"Take control":"Watch flight");
        b.title=watching?"Continue with your own controls":"Restart from the title with 53 seconds of recorded controls";
    }
}
function takeControl() {
    if(!watching&&!fresh)return;
    const ended=watching&&cpu.ticks===flight.length;
    if(watching&&running)$("status").textContent="Running";
    watching=fresh=false;
    flightButton();
    if(ended&&!tape.opened)setRun(true);
}
function setRun(val,stepped=false) {
    if(val&&cpu.halted){toast("CPU halted. Reset to run again.");return;}
    if(val)continueHere();
    const capture=!val&&(running||stepped);
    if(val&&!running)skipBreak=breaks.has(cpu.pc);
    running=val;steppingFrame=false;clock=gateBudget=0;
    if(tab==="studio")resumeStudio=false;
    $("power").innerHTML=icon(val?"pause":"play")+(val?"Pause":"Run");
    $("power").title=val?"Pause simulation (F5)":"Run simulation (F5)";
    $("led").classList.toggle("paused",!val);
    $("status").textContent=cpu.halted?"Halted":val?(watching?"Demo":"Running"):"Paused";
    if(capture){cpu.capture(true,timed);$("fps").textContent="0";}
    refresh(true);
}
function select(name) {
    if(name==="studio"&&tab!=="studio"){
        resumeStudio=running;
        if(running)setRun(false);
    }else if(tab==="studio"&&name!=="studio"&&resumeStudio&&!cpu.halted){
        setRun(true);
    }
    tab=name;
    for(const el of document.querySelectorAll(".view"))el.classList.toggle("visible",el.id===name);
    for(const el of document.querySelectorAll("[data-tab]"))el.classList.toggle("chosen",el.dataset.tab===name);
    if(name==="logic") {logic.fit();logic.update(running);}
    if(name==="machine")$("screen").focus({preventScroll:true});
    if(name==="code")follow=!running;
    refresh(true);
}
for(const el of document.querySelectorAll("[data-tab]"))el.onclick=()=>select(el.dataset.tab);
function frameComplete() {
    history.shift();history.push(cpu.lastSteps);
    frames++;
    nextCharacter();
    tape.mark();
    $("bezel").classList.toggle("basic",!!(cpu.output&256));
    if(watching){
        showKeys(cpu.keys);
        if(cpu.ticks===flight.length){
            if(running)setRun(false);
            toast("Wave 4 · Press a game key to take control");
        }
    }
}
function historyBar() {
    flightButton();
    $("historyBar").hidden=!tape.opened;
    $("rewind").setAttribute("aria-expanded",String(tape.opened));
    if(!tape.opened)return;
    $("pastFrame").max=tape.rows.length-1;
    $("pastFrame").value=tape.index;
    $("pastStep").max=tape.lastOffset;
    $("pastStep").value=tape.offset;
    $("pastStep").disabled=!tape.lastOffset;
    $("pastNumber").textContent=String(cpu.ticks).padStart(5,"0");
    $("pastOffset").textContent=tape.offset.toLocaleString("en-US");
    $("stepBack").disabled=cpu.steps===tape.earliest;
    $("frameBack").disabled=tape.index===0;
}
function review() {
    if(running)setRun(false);
    resumeStudio=false;
    stopEffects();
    tape.open();
    historyBar();
}
function visit(step) {
    tape.seek(step,timed);
    $("status").textContent=cpu.halted?"Halted":step===tape.tip?"Paused":"Review";
    $("bezel").classList.toggle("basic",!!(cpu.output&256));
    showKeys(cpu.keys);
    history.fill(0);
    for(let i=0;i<history.length;i++)
        history[i]=tape.rows[tape.index-i]?.lastSteps||0;
    history.reverse();
    follow=true;
    historyBar();
    refresh(true);
}
function continueHere() {
    if(tape.opened){
        if(tape.commit())inputQueue.length=0;
        historyBar();
        applyKeys();
    }
    if(watching&&cpu.ticks===flight.length){
        watching=fresh=false;
        flightButton();
        applyKeys();
    }
}
function latest() {
    visit(tape.tip);
    tape.commit();
    historyBar();applyKeys();
}
$("rewind").onclick=()=>tape.opened?latest():review();
$("latest").onclick=latest;
$("pastFrame").oninput=e=>visit(tape.rows[+e.target.value].steps);
$("pastStep").oninput=e=>visit(tape.current.steps+(+e.target.value));
$("frameBack").onclick=()=>visit(tape.rows[tape.index-1].steps);
$("stepBack").onclick=()=>visit(cpu.steps-1);
function showOrigin(position,message) {
    if(position<tape.earliest){toast("That instruction is outside the retained frames.");return;}
    review();visit(position);select("code");
    toast(message+" · $"+hex(cpu.pc));
}
function drawingOrigin(slot,second=false) {
    if(slot<0){toast("The sky is a background ROM. Pick an object to find its PUT.");return;}
    showOrigin(tape.origin(slot,second),"Object "+slot+" · "+(second?"attributes":"position"));
}
$("putOrigin").onclick=()=>{
    if(running)setRun(false);
    const point=probes.at(probes.h,probes.v);
    drawingOrigin(point.layer);
};
function latchKeys() {
    // A short press during a slow gate frame belongs to the NEXT frame.
    if(cpu.steps===cpu.start){
        cpu.keys=watching?flight[cpu.ticks]:keys|pending;
        if(!watching&&hasPointer()){
            pointer.sample(cpu);
            // Rewind also needs the upper address byte sampled at this boundary.
            tape.current.aux=cpu.aux;
        }
        pending=0;
    }
}
function next(how) {
    resumeStudio=false;
    if(running)setRun(false);
    if(cpu.halted)return;
    continueHere();
    if(how==="frame"&&accurate) {
        // Reuse the time-sliced gate loop so even long frame steps can
        // be interrupted with Pause while the interface stays responsive.
        setRun(true);
        steppingFrame=true;
        $("status").textContent="To frame";
        return;
    }
    latchKeys();
    const old=cpu.ticks;
    try {
        if(how==="frame")cpu.frame(cpu.keys);
        else if(accurate) cpu.gateStep(timed);
        else {cpu.capture();cpu.step();}
    } catch(e) {toast(e.message);}
    if(cpu.ticks!==old)frameComplete();
    follow=true;setRun(false,true);
}
function restart(demo=false) {
    stopEffects();
    watching=demo;fresh=!demo;skipBreak=false;
    cpu.reset(timed);history.fill(0);keys=pending=0;lastPaint=null;inputQueue.length=0;held.clear();applyKeys();
    pointer.clear();tape.clear();historyBar();
    $("bezel").classList.remove("basic");
    setRun(true);toast(demo?"Recorded flight · Press a game key to take control":"Computer restarted");
}
$("power").onclick=()=>setRun(!running);
$("step").onclick=()=>next("step");
$("frame").onclick=()=>next("frame");
$("reset").onclick=()=>restart();
$("flight").onclick=()=>{
    if(watching){
        takeControl();applyKeys();
        if(!running)setRun(true);
    }else if(fresh&&cart.rom===original.rom&&flight.length)restart(true);
    $("screen").focus({preventScroll:true});
};
let raster;
$("engine").onchange=e=>{
    if(steppingFrame)setRun(false);
    timed=e.target.value==="timed";
    accurate=e.target.value!=="fast";gateBudget=0;clock=0;
    if(accurate)raster??=new G16.NandRaster(video,cart.art,probes.blocks);
    video.renderer=accurate?raster:null;
    lastPaint=probes.focus=null;
    if(!timed)cpu.timedTrace=null;
    else if(!running)cpu.timedTrace=cpu.fabric.timedInstruction(cpu.previous,cpu);
    logic.last=null;
    refresh(true);
    toast(timed?"Timed NAND · Gate delays and latches":accurate?"NAND engine · CPU and display":"Instruction engine · 60 frames per second");
};
document.addEventListener("change",e=>{if(e.target.tagName==="SELECT")e.target.blur();});
$("speed").onchange=e=>{speed=+e.target.value;clock=0;};
function full() {
    const area=$("bezel");
    if(document.fullscreenElement)document.exitFullscreen();
    else if(area.classList.contains("theater"))area.classList.remove("theater");
    else {
        select("machine");
        if(area.requestFullscreen)area.requestFullscreen().catch(()=>area.classList.add("theater"));
        else area.classList.add("theater");
    }
}
$("full").onclick=$("exitfull").onclick=full;
const panel=$("screen");
const useMouse=()=>hasPointer()&&!panel.classList.contains("probing")&&!tape.opened;
function locate(e){
    const box=panel.getBoundingClientRect();
    pointer.move((e.clientX-box.left)*320/box.width,(e.clientY-box.top)*180/box.height);
}
panel.addEventListener("pointermove",e=>{
    if(useMouse()&&!watching)locate(e);
});
panel.addEventListener("pointerleave",()=>{if(!pointer.mask)pointer.point=0;});
panel.addEventListener("pointerdown",e=>{
    if(!useMouse()||e.button>2)return;
    e.preventDefault();
    panel.focus({preventScroll:true});
    panel.setPointerCapture(e.pointerId);
    takeControl();
    locate(e);
    pointer.button(e.button,true);
});
panel.addEventListener("pointerup",e=>{
    pointer.button(e.button,false);
    if(e.pointerType==="touch")pointer.point=0;
});
panel.addEventListener("lostpointercapture",()=>{pointer.mask=0;});
panel.addEventListener("pointercancel",()=>pointer.clear());
panel.addEventListener("contextmenu",e=>{if(hasPointer())e.preventDefault();});
panel.addEventListener("wheel",e=>{
    if(!useMouse()||watching||cpu.ram[cart.symbols.task[0]]<2||e.ctrlKey)return;
    e.preventDefault();
    pointer.wheel(e.deltaY);
},{passive:false});
panel.ondblclick=()=>{if(!hasPointer())full();};
function help() {
    if($("instructions").open){$("instructions").close();return;}
    $("instructions").showModal();
}
$("help").onclick=help;
$("close").onclick=help;
function toggleSound() {
    if(!audio)audio=new AudioContext();
    audio.resume();
    soundEnabled=!soundEnabled;
    if(!soundEnabled)stopEffects();
    $("mute").innerHTML=icon(soundEnabled?"on":"off");
    $("mute").title=(soundEnabled?"Mute":"Enable")+" effects (M)";
}
$("mute").innerHTML=icon("off");$("mute").onclick=toggleSound;
const audioBuffers=new Map(),voices=new Map();
function stopEffects() {
    for(const node of voices.values())node.stop();
    voices.clear();
}
cpu.onSound=id=>{
    pulse=performance.now();
    if(!soundEnabled||!audio||id<1||id>8)return;
    playEffect(id);
};
$("listen").onclick=()=>{
    if(!audio)audio=new AudioContext();
    audio.resume();
    playEffect(probes.effectData().id);
};
function playEffect(id){
    if(!audioBuffers.has(id)) {
        const pcm=G16.effectPCM(id);
        const buffer=audio.createBuffer(2,pcm.length,pcm.rate);
        for(const [channel,data] of [pcm.left,pcm.right].entries()){
            const dest=buffer.getChannelData(channel);
            for(let i=0;i<pcm.length;i++)dest[i]=data[i]/32768;
        }
        audioBuffers.set(id,buffer);
    }
    const node=audio.createBufferSource();
    node.buffer=audioBuffers.get(id);
    node.connect(audio.destination);
    voices.get(id)?.stop();
    node.onended=()=>{if(voices.get(id)===node)voices.delete(id);};
    voices.set(id,node);
    node.start();
}
const keyMap={ArrowLeft:1,ArrowUp:1,KeyA:1,ArrowRight:2,ArrowDown:2,KeyD:2,Space:4,Enter:4,KeyZ:4,KeyX:8,ShiftLeft:8,ShiftRight:8,KeyP:16,Escape:32};
const held=new Map();
function showKeys(mask){
    for(const el of document.querySelectorAll("[data-mask],[data-key]"))
        el.classList.toggle("held",!!(mask & +(el.dataset.mask||el.dataset.key)));
}
function applyKeys() {
    keys=0;
    for(const v of held.values())keys|=v;
    showKeys(watching||tape.opened?cpu.keys:keys);
}
function key(e,down) {
    if(!down&&held.delete(e.code)){applyKeys();return;}
    if($("instructions").open||e.ctrlKey||e.metaKey||e.altKey)return;
    if(["INPUT","SELECT","TEXTAREA"].includes(e.target.tagName)) {
        if(e.code==="Escape")e.target.blur();
        return;
    }
    if(e.code==="Escape"&&(document.fullscreenElement||$("bezel").classList.contains("theater"))){
        if(down)full();return;
    }
    if(tab==="machine" && (cpu.output&256)) {
        const c=e.key==="Enter"?"\r":e.key==="Backspace"?"\b":e.key.length===1?e.key:null;
        if(c!==null){e.preventDefault();if(down)enqueue(c);return;}
    }
    const m=keyMap[e.code];
    if(m) {
        if(e.code==="Enter"&&e.target.tagName==="BUTTON")return;
        e.preventDefault();
        if(down){takeControl();if(!e.repeat)pending|=m;held.set(e.code,m);}
        else held.delete(e.code);
        applyKeys();return;
    }
    const fn={F5:()=>setRun(!running),F7:()=>next("step"),F10:()=>next("step"),F8:()=>next("frame"),
              KeyF:full,KeyM:toggleSound,Slash:help}[e.code];
    if(fn){e.preventDefault();if(down&&!e.repeat)fn();}
}
window.addEventListener("keydown",e=>key(e,true));
window.addEventListener("keyup",e=>key(e,false));
window.addEventListener("blur",()=>{pointer.clear();held.clear();pending=0;applyKeys();});
for(const el of document.querySelectorAll("[data-key]")) {
    el.onpointerdown=e=>{e.preventDefault();el.setPointerCapture(e.pointerId);takeControl();const m=+el.dataset.key;held.set(el,m);pending|=m;applyKeys();};
    el.onlostpointercapture=()=>{held.delete(el);applyKeys();};
}
const parts=[
    ["Controller","keys","Keys + mouse","Controller","keys"],
    ["Cartridge","rom","Sundiver","Cartridge","rom"],
    ["Processor","cpu","G16 · 16 bit","Arithmetic unit","sum"],
    ["Work RAM","ram","4,096 words","Work RAM","address"],
    ["Display","monitor","320 × 180","Colour mixer","colour"],
    ["Audio","sound","8 voices","Effect voice","left"]
];
$("map").innerHTML=parts.map(([name,img,desc],i)=>'<button data-part="'+i+'">'+icon(img)+
    '<span><strong>'+name+'</strong><small>'+desc+'</small></span></button>').join("");
for(const b of $("map").children)b.onclick=()=>{
    part=+b.dataset.part;
    $("readout").scrollTop=0;inspector();
};
function drill() {
    const [,,,comp,signal]=parts[part];
    logic.choose(comp,signal,part===2?7:part===5?9:0);select("logic");
}
$("drill").onclick=drill;
$("screen").onclick=e=>{
    if(!$("screen").classList.contains("probing"))return;
    $("screen").classList.remove("probing");
    const box=$("screen").getBoundingClientRect();
    probes.h=4*Math.min(319,Math.max(0,Math.floor((e.clientX-box.left)*320/box.width)));
    probes.v=4*Math.min(179,Math.max(0,Math.floor((e.clientY-box.top)*180/box.height)));
    logic.choose("Colour mixer");select("logic");
};
$("readout").onclick=e=>{
    const a=e.target.closest("[data-target]");
    if(!a)return;
    if(a.dataset.target==="logic")drill();
    else if(a.dataset.target==="sfx"){logic.choose("Audio port","sfx");select("logic");}
    else if(a.dataset.target==="packet"){logic.choose("HDMI audio packet");select("logic");}
    else if(a.dataset.target==="pixel") {
        setRun(false);$("screen").classList.add("probing");
        toast("Click a pixel on the game screen");
    }
    else if(a.dataset.target==="memory"){goMem("ram",cpu.lastWrite);select("memory");}
    else select(a.dataset.target);
};
const row=(k,v,kind="")=>'<div class="row"><label>'+k+'</label><b class="'+kind+'">'+v+'</b></div>';
const reg=(n,k,v)=>'<div class="row"><em>'+n+'</em><label>'+k+'</label><b>'+hex(v)+'</b></div>';
const block=(title,text,grow=false)=>'<div class="block'+(grow?' grow':'')+'"><div class="eyebrow">'+title+'</div>'+text+'</div>';
const jump=(tab,text)=>'<button class="jump" data-target="'+tab+'">'+text+' ↗</button>';
function graph() {
    const max=Math.max(30000,...history);
    const d=history.map((n,i)=>(i?"L":"M")+i*4+" "+(46-43*n/max).toFixed(1)).join(" ");
    return '<svg class="wave" viewBox="0 0 276 48" preserveAspectRatio="none"><path d="M0 10H276M0 26H276M0 42H276" fill="none" stroke="#31363f" stroke-dasharray="3,4"/><path d="'+d+' L276 48 H0Z" fill="#67dfbd14"/><path d="'+d+'" fill="none" stroke="currentColor" stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg>';
}
function sampled(name) {
    return running?cpu.fabric.read(name,cpu.sample):cpu[name];
}
function inspector() {
    const pc=sampled("pc"),[op,arg]=disasm(cpu.rom,pc);
    const src=cart.locations[pc];
    $("partName").textContent=parts[part][0];
    $("tickLabel").textContent="FRAME  "+String(cpu.ticks).padStart(5,"0");
    const switches=watching||tape.opened?cpu.keys:keys;
    const lives=[switches,true,running,running,cpu.front.length,performance.now()-pulse<180];
    for(let i=0;i<parts.length;i++) {
        const b=$("map").children[i];
        b.classList.toggle("picked",i===part);
        b.classList.toggle("live",!!lives[i]);
    }
    let html="";
    if(part===2) {
        html=block("Registers",reg("PC","Program counter",pc)+reg("A","Accumulator",sampled("a"))+
            reg("X","Index",sampled("x"))+reg("SP","Data stack",sampled("sp"))+reg("RP","Return stack",sampled("rp")))+
            block(running?"Sampled instruction":"Next instruction",
            '<div class="opline"><span class="address">$'+hex(pc)+'</span><b>'+op+'</b><span>'+arg+'</span></div>'+
            bits(cpu.rom[pc]) + jump("logic","Trace NAND gates"))+
            (timed&&cpu.timedTrace?
                block("Timed instruction",row("CPU delay",cpu.timedTrace.events.length-cpu.timedTrace.phases.length+" τ")+
                      row("Wire changes",cpu.timedTrace.events.reduce((total,set)=>total+set.length,0).toLocaleString("en-US"))+
                      row("Steps in frame",(cpu.steps-cpu.start).toLocaleString("en-US")),true):
                block("Instruction activity",graph()+'<div class="meta"><span>'+cpu.lastSteps.toLocaleString("en-US")+' / frame</span><span>'+
                (cpu.lastSteps/1500).toFixed(1)+'% budget</span></div>',true));
    } else if(part===0) {
        const point=(cpu.keys>>8)|(cpu.aux&0xff00);
        html=block("Input bus",bits(cpu.keys)+row("Port value","$"+hex(cpu.keys)))+
          block(watching||tape.opened?"Recorded switches":"Live switches",["Left","Right","Fire","Flux","Pause","Desk"].map((n,i)=>row(n,switches&(1<<i)?"Closed":"Open",switches&(1<<i)?"on":"")).join(""))+
          block("Keyboard and mouse",row("Auxiliary","$"+hex(cpu.aux))+
            row("Pointer",point&&hasPointer()?((point-1)%320)+", "+Math.floor((point-1)/320):"—")+
            row("Select",cpu.keys&128?"Down":"Up")+jump("logic","Inspect input pins"));
    } else if(part===1) {
        html=block("Glimmer cartridge",row("Title",escape(cart.title))+row("System",cart.symbols.task?"Beacon 1.1":"G16")+
            row("Words",cart.rom.length)+row("Address space","16K × 16"))+
            block("Program memory",row("Address","$"+hex(pc))+row("Word","$"+hex(cpu.rom[pc]))+bits(cpu.rom[pc]))+
            block("Source map",row("File",src?escape(src[0]):"runtime")+row("Line",src?src[1]:"—")+jump("code","Open source"));
    } else if(part===3) {
        html=block("Allocation",row("Static words",cart.used)+row("Free words",4096-cart.used)+row("Last write","$"+hex(cpu.lastWrite)))+
            block("Live watches",["score","lives","wave","charge","pilot","alive","age"].filter(name=>cart.symbols[name]).map(name=>row(name,cpu.ram[cart.symbols[name][0]])).join(""))+
            block("Address bus",bits(cpu.lastWrite,12)+jump("memory","Inspect work RAM"));
    } else if(part===4) {
        const ink=Array.from(video.pens.slice(0,32)).map(c=>{
            const v=video.lookup[c];return '<span style="background:rgb('+(v&255)+','+((v>>>8)&255)+','+((v>>>16)&255)+')"></span>';
        }).join("");
        html=block("Scanout",row("Logical","320 × 180")+row("On HDMI","1280 × 720")+row("Refresh","60 Hz")+
             row("Objects",Math.floor(cpu.front.length/2)+" / 255"))+
             block("Palette · banks 0–1",'<div class="tilesGrid">'+ink+'</div>'+row("Colour","RGB565"))+
             block("Display list",row("Front words",cpu.front.length)+row("Back words",cpu.back.length)+jump("pixel","Probe a pixel")+jump("logic","Trace colour mixer"));
    } else {
        html=block("Effects port",row("Last event","$"+hex(cpu.sound))+bits(cpu.sound)+row("Output",soundEnabled?"Enabled":"Muted"))+
             block("Events",G16.effectNames.map((name,i)=>row(name,hex(i+1,2),cpu.sound===i+1?"on":"")).join(""))+
             block("48 kHz stereo",jump("logic","Inspect a voice")+jump("packet","Trace HDMI audio")+jump("sfx","Inspect SFX"));
    }
    $("readout").innerHTML=html;
}
const byLine=new Map(), assembly=new Map(), addresses=[];
function indexSource(){
    byLine.clear();assembly.clear();openFile="";
    addresses.length=0;
    assemblyBase=-1;stackCapture=-1;caller=null;
    $("file").replaceChildren();$("variables").replaceChildren();
    for(const [pc,[file,n]] of Object.entries(cart.locations)){
        const key=file+"#"+n;
        if(!byLine.has(key))byLine.set(key,+pc);
    }
    for(const name of Object.keys(cart.sources))$("file").add(new Option(name,name));
    names=Object.entries(cart.symbols).sort((a,b)=>a[1][0]-b[1][0]);
    for(const [name,[i]] of names)$("variables").add(new Option(name,i));
    $("variables").disabled=!names.length;
}
let openFile="",hotSource,comingFrom,stackCapture=-1,caller=null;
let assemblyBase=-1,assemblyEnd=0;
function highlight(text) {
    if(text.trimStart().startsWith("#"))return '<span class="comment">'+escape(text)+'</span>';
    return escape(text).replace(/"[^"]*"|(?:#|'|\/\/).*|\b(?:if|else|elseif|while|for|to|return|proc|var|const|let|and|or|not|xor|end|break|continue|then|include|step|0x[\da-f]+|0b[01]+|\d+)\b/gi,
        token=>'<span class="'+(token[0]==='"'?"literal":/^[#'/]/.test(token)?"comment":/^\d/.test(token)?"numlit":"keyword")+'">'+token+'</span>');
}
function lineButton(pc,value) {
    return '<button '+(pc===undefined?'disabled':'data-break="'+pc+'" class="'+(breaks.has(pc)?"stop":"")+'"')+'>'+value+'</button>';
}
function loadSource(file) {
    if(!file||openFile===file)return;
    openFile=file;$("file").value=file;
    $("sourceLines").innerHTML=cart.sources[file].map((s,i)=>{
        const pc=byLine.get(file+"#"+(i+1));
        return '<div class="line">'+lineButton(pc,i+1)+'<code>'+highlight(s)+'</code></div>';
    }).join("");
    $("sourceLines").scrollTop=0;
}
function loadAssembly() {
    for(let pc=0;pc<cart.dataStart;pc+=cpu.rom[pc]===32?2:1) {
        assembly.set(pc,addresses.length);
        addresses.push(pc);
    }
    $("assemblyLines").innerHTML='<div style="height:'+addresses.length*25+'px"></div>';
}
// One row every 25 CSS pixels, with two spacers preserving the complete
// scroll range. No need to build thousands of DOM nodes to read one PUT.
function paintAssembly(center=false) {
    const view=$("assemblyLines"),height=view.clientHeight;
    if(!height||!addresses.length)return;
    const hot=assembly.get(sampled("pc")),picked=assembly.get(caller);
    const focus=picked??hot;
    if(center&&focus!==undefined) {
        const top=focus*25+8-view.scrollTop;
        if(top<55||top>height-60)view.scrollTop=focus*25+8-height*.42;
    }
    const from=Math.max(0,Math.floor((view.scrollTop-8)/25)-10);
    const end=Math.min(addresses.length,from+Math.ceil(height/25)+22);
    if(from!==assemblyBase||end!==assemblyEnd){
        const rows=['<div style="height:'+from*25+'px"></div>'];
        for(let i=from;i<end;i++){
            const pc=addresses[i],[op,arg]=disasm(cpu.rom,pc);
            rows.push('<div class="line">'+lineButton(pc,hex(pc))+'<code><span class="raw">'+hex(cpu.rom[pc])+
              '</span>   <span class="ins">'+op.toUpperCase().padEnd(6)+'</span>'+arg+'</code></div>');
        }
        rows.push('<div style="height:'+(addresses.length-end)*25+'px"></div>');
        view.innerHTML=rows.join("");
        assemblyBase=from;assemblyEnd=end;
    }
    for(const c of ["current","caller"])view.querySelector("."+c)?.classList.remove(c);
    if(hot>=from&&hot<end)view.children[hot-from+1].classList.add("current");
    if(picked>=from&&picked<end)view.children[picked-from+1].classList.add("caller");
}
$("assemblyLines").onscroll=()=>paintAssembly();
new ResizeObserver(()=>paintAssembly()).observe($("assemblyLines"));
function centerIn(container,el) {
    if(!el)return;
    const dh=el.getBoundingClientRect().top-container.getBoundingClientRect().top;
    if(dh<55||dh>container.clientHeight-60)container.scrollTop+=dh-container.clientHeight*.42;
}
function codeView() {
    if(!assembly.size)loadAssembly();
    const pc=sampled("pc"),src=cart.locations[pc];
    const calls=$("callStack");
    if((running?-2:cpu.captureId)!==stackCapture) {
        stackCapture=running?-2:cpu.captureId;
        caller=null;
        calls.replaceChildren();
        if(running)calls.add(new Option("Pause to inspect",""));
        else {
            const add=(word,label)=>{
                const place=cart.locations[word];
                calls.add(new Option(label+" · $"+hex(word)+(place?" · "+place[0]+" "+place[1]:""),word));
            };
            add(pc,"PC");
            for(let n=cpu.rp-1;n>=0;n--){
                const call=(cpu.returns[n]-1)&16383;
                if(cpu.rom[call]>>>14===3)add(call,"Caller "+(cpu.rp-n));
            }
        }
        calls.disabled=calls.length<2;
    }
    const reference=caller===null?null:cart.locations[caller];
    if(reference)loadSource(reference[0]);
    else if(follow&&src)loadSource(src[0]);
    else if(!openFile)loadSource($("file").value);
    hotSource?.classList.remove("current");comingFrom?.classList.remove("caller");
    hotSource=src&&src[0]===openFile?$("sourceLines").children[src[1]-1]:null;
    comingFrom=reference?$("sourceLines").children[reference[1]-1]:null;
    hotSource?.classList.add("current");comingFrom?.classList.add("caller");
    if(comingFrom||follow)centerIn($("sourceLines"),comingFrom||hotSource);
    paintAssembly(follow||caller!==null);
    $("followPC").classList.toggle("active",follow);
}
$("callStack").onchange=e=>{
    caller=e.target.selectedIndex>0?+e.target.value:null;
    follow=caller===null;codeView();
};
$("file").onchange=e=>{caller=null;$("callStack").selectedIndex=0;follow=false;loadSource(e.target.value);codeView();};
$("followPC").onclick=()=>{caller=null;$("callStack").selectedIndex=0;follow=!follow;codeView();};
for(const id of ["sourceLines","assemblyLines"]) {
    $(id).addEventListener("wheel",()=>{follow=false;$("followPC").classList.remove("active");},{passive:true});
    $(id).onclick=e=>{
        const button=e.target.closest("[data-break]");
        if(!button)return;
        const address=+button.dataset.break;
        if(breaks.has(address))breaks.delete(address);
        else breaks.add(address);
        document.querySelectorAll('[data-break="'+address+'"]').forEach(
            el=>el.classList.toggle("stop",breaks.has(address)));
        toast((breaks.has(address)?"Breakpoint at $":"Cleared $")+hex(address));
    };
}
$("clearBreak").onclick=()=>{breaks.clear();for(const b of document.querySelectorAll(".stop"))b.classList.remove("stop");};
let bank="ram",memAddr=0,pageBase=0;
let names;
indexSource();
const cells=Object.fromEntries(Object.entries(probes.banks).map(([label,[name]])=>[name,label]));
const readers=Object.fromEntries(Object.entries(probes.readers).map(([label,name])=>[name,label]));
const rendered=()=>bank==="frame"||bank==="index";
const pixelBank=()=>rendered()||bank==="sky";
function bankData() {
    if(!rendered())return cpu[bank]??cart.art[bank];
    if(probes.focus!==cpu.front){
        video.render(cpu.front,cpu.mode);
        probes.focus=cpu.front;
    }
    return video[bank];
}
const pageSize=128;
function goMem(name,at) {
    bank=name;
    memAddr=Math.max(0,Math.min(Math.max(0,bankData().length-1),at|0));
    pageBase=memAddr&~(pageSize-1);
    $("memoryType").value=name;
    $("address").value=hex(memAddr);
    memoryView();
}
$("variables").onchange=e=>goMem("ram",Number(e.target.value));
$("writer").onclick=()=>{
    if(running)setRun(false);
    if(bank==="ram")showOrigin(cpu.storeAt[memAddr],"Write to $"+hex(memAddr));
    else if(bank==="front")drawingOrigin(memAddr>>1,!!(memAddr&1));
    else if(rendered())drawingOrigin(video.object[memAddr]);
};
$("readPath").onclick=()=>{
    const c=probes.columns[bank],words=bankData();
    c.to=memAddr;
    c.from=(c.to-1)&(c.depth-1);
    const diff=words[c.from]^words[c.to];
    // Start on a changing bit when the two words are different.
    c.bit=diff?31-Math.clz32(diff&-diff):0;
    logic.choose(readers[bank]);
    select("logic");
};
$("readLatch").onclick=()=>{
    const key=probes.readers[logic.part],c=probes.columns[key];
    probes.address=c.to;
    logic.choose(cells[key],"q",c.bit);
};
$("traceWord").onclick=()=>{
    if(pixelBank()) {
        probes.h=(memAddr%320)*4;probes.v=Math.floor(memAddr/320)*4;
        logic.choose(bank==="index"?"Sprite fetch":bank==="sky"?"720p raster":"Colour mixer");
    } else {
        probes.address=memAddr;
        logic.choose(cells[bank]);
    }
    select("logic");
};
$("memoryType").onchange=e=>goMem(e.target.value,0);
$("address").onkeydown=e=>{if(e.key==="Enter")$("memGo").click();};
$("memGo").onclick=()=>{
    const text=$("address").value.trim();
    if(!/^[\da-f]{1,4}$/i.test(text)){toast("Enter a hexadecimal address");return;}
    goMem(bank,parseInt(text,16));
};
$("pageL").onclick=()=>goMem(bank,pageBase-pageSize);
$("pageR").onclick=()=>goMem(bank,pageBase+pageSize);
$("words").onclick=e=>{
    if(e.target.dataset.addr!==undefined)goMem(bank,+e.target.dataset.addr);
};
$("watch").onclick=e=>{
    const el=e.target.closest("[data-addr]");
    if(el)goMem("ram",+el.dataset.addr);
};
function memoryView() {
    const arr=bankData(),n=arr.length;
    if(memAddr>=n){memAddr=Math.max(0,n-1);pageBase=memAddr&~(pageSize-1);}
    const val=arr[memAddr]||0;
    $("traceWord").hidden=!cells[bank]&&!pixelBank();
    $("readPath").hidden=!readers[bank];
    $("traceWord").textContent=pixelBank()?"Trace this pixel ↗":"Trace stored bits ↗";
    $("writer").hidden=bank!=="ram"&&bank!=="front"&&!rendered();
    $("writer").textContent=bank==="ram"?"Find last write ↗":"Find drawing instruction ↗";
    $("writer").disabled=!n||(bank==="ram"?!cpu.written[memAddr]:rendered()&&video.object[memAddr]<0);
    const last=Math.min(pageBase+pageSize,n);
    let s='<div class="hexrow"><span>ADDR</span>'+Array.from({length:8},(_,i)=>'<span>+'+i+'</span>').join("")+'<span>ASCII</span></div>';
    for(let i=pageBase;i<last;i+=8) {
        s+='<div class="hexrow"><span>'+hex(i)+'</span>';
        let ascii="";
        for(let j=i;j<i+8;j++){
            const w=arr[j]??0;
            s+=j<n?'<button data-addr="'+j+'" class="'+(j===memAddr?"selected":w?"":"zero")+'">'+hex(w)+'</button>':'<span></span>';
            ascii+=w>=32&&w<=126?String.fromCharCode(w):"·";
        }
        s+='<span class="ascii">'+escape(ascii)+'</span></div>';
    }
    if(!n)s+='<div class="pad note">Empty between frames. Pause mid-frame to inspect new commands.</div>';
    if($("words").innerHTML!==s)$("words").innerHTML=s;
    $("pageInfo").textContent=n?hex(pageBase)+" – "+hex(last-1):"Empty";
    $("pageL").disabled=pageBase===0;
    $("pageR").disabled=last>=n;
    const ref=bank==="ram"&&names.find(([name,[base,len]])=>memAddr>=base&&memAddr<base+len);
    if(ref&&document.activeElement!==$("variables"))$("variables").value=ref[1][0];
    const colour=["pens","raster","frame"].includes(bank) ? video.lookup[val] : null;
    const rgb=colour===null?"":"#"+hex(colour&255,2)+hex(colour>>>8&255,2)+hex(colour>>>16&255,2);
    $("wordInfo").innerHTML=row("Address","$"+hex(memAddr))+bits(val)+row("Hex","$"+hex(val))+
        (pixelBank()?row("Pixel",(memAddr%320)+", "+Math.floor(memAddr/320)):"")+
        (rgb?row("RGB565",'<i class="sampleColour" style="background:'+rgb+'"></i>'+rgb):"")+
        row("Unsigned",val)+row("Signed",signed(val))+(ref?row("Name",escape(ref[0])+(ref[1][1]>1?"["+(memAddr-ref[1][0])+"]":"")):"");
    $("watch").innerHTML='<div class="eyebrow">Watches</div>'+["score","lives","wave","charge","pilot","alive","age","random"].filter(name=>cart.symbols[name]).map(
        name=>'<div data-addr="'+cart.symbols[name][0]+'">'+row(name,cpu.ram[cart.symbols[name][0]])+'</div>').join("");
}
function refresh(force=false) {
    if(tab==="machine"){
        // Keep the host crosshair for flight, probing and slow stepping.
        // A live Beacon desktop draws its own cursor in the display list.
        const desk=hasPointer()&&cpu.ram[cart.symbols.task[0]]!==1;
        panel.classList.toggle("beaconCursor",!!(desk&&running&&!accurate&&useMouse()&&
                              pointer.point&&cpu.ram[cart.symbols.pointer[0]]));
        if(lastPaint!==cpu.front) {
            video.paint(pixels,cpu.front,cpu.mode);ctx.putImageData(img,0,0);lastPaint=cpu.front;
            probes.focus=cpu.front;
        }
        if(force)inspector();
    }else if(tab==="logic"&&force)logic.update(running);
    else if(tab==="code"&&force)codeView();
    else if(tab==="memory"&&force)memoryView();
}
function breakpoint() {
    follow=true;setRun(false);select("code");toast("Stopped before $"+hex(cpu.pc));
}
let lastUpdate=0;
function loop(now) {
    if(!lastClock)lastClock=measure=now;
    const dt=Math.min(70,now-lastClock);
    lastClock=now;
    try {
        if(running&&!cpu.halted) {
            if(accurate) {
                gateBudget=Math.min(30,gateBudget+dt*.74*speed);
                const start=performance.now();
                while(gateBudget>0 && performance.now()-start<Math.min(gateBudget,15)) {
                    for(let k=0;k<(timed?4:32)&&!cpu.halted;k++) {
                        if(!skipBreak&&breaks.has(cpu.pc)){breakpoint();break;}
                        skipBreak=false;
                        latchKeys();
                        cpu.gateStep(timed);
                        if(cpu.steps===cpu.start) {
                            frameComplete();
                            if(!running)break;
                            if(steppingFrame){follow=true;setRun(false);break;}
                        } else if(!cpu.halted&&cpu.steps-cpu.start>=150000) {
                            throw Error("No SHOW or HALT within 150,000 instructions");
                        }
                    }
                    if(!running||cpu.halted)break;
                }
                gateBudget-=performance.now()-start;
            } else {
                clock+=dt*.06*speed;
                while(clock>=1&&running&&!cpu.halted) {
                    latchKeys();
                    const finished=cpu.frame(cpu.keys,breaks.size?breaks:null,skipBreak);
                    skipBreak=false;
                    if(!finished){breakpoint();break;}
                    if(!cpu.halted)frameComplete();
                    clock-=1;
                }
            }
            if(cpu.halted)setRun(false);
            const check=!inspecting&&now-lastUpdate>=(tab==="machine"?118:tab==="code"?235:120);
            if(check)lastUpdate=now;
            refresh(check);
        }
        if(tab==="logic"&&!inspecting)logic.animate(now);
        if(now-measure>=1000) {
            $("fps").textContent=running?Math.round(frames*1000/(now-measure)):0;
            measure=now;frames=0;
        }
    } catch(e) {console.error(e);setRun(false);toast(e.message);}
    requestAnimationFrame(loop);
}
function install(result,title) {
    Object.assign(cart,result,{title});
    cpu.rom.fill(1);cpu.rom.set(result.rom);
    breaks.clear();skipBreak=false;
    indexSource();
    bank="ram";memAddr=pageBase=0;
    $("memoryType").value="ram";$("address").value="0000";
    $("map").children[1].querySelector("small").textContent=title;
    $("screen").classList.remove("probing");
    $("screen").setAttribute("aria-label",title+" running on Genesis");
    probes.focus=null;part=2;
    resumeStudio=false;
    select("machine");restart();
    toast(title+" · "+result.rom.length.toLocaleString("en-US")+" ROM words");
}
new Studio(original,install,highlight);
cpu.frame();frameComplete();flightButton();setRun(true);requestAnimationFrame(loop);
})();
