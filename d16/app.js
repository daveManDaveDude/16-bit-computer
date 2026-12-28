"use strict";
(()=>{
const $=id=>document.getElementById(id), canvas=$("play"), ctx=canvas.getContext("2d",{alpha:false});
const frame=ctx.createImageData(320,180),paint=new Uint32Array(frame.data.buffer);
const bytes=(()=>{const raw=atob(media64),out=new Uint8Array(raw.length);
    for(let i=0;i<raw.length;i++)out[i]=raw.charCodeAt(i);
    return out;})();
const original=new D16Game(cart,fabric,bytes);
const procedures=Object.entries(cart.labels).filter(([name])=>name.startsWith("proc.")).sort((a,b)=>b[1]-a[1]);
const scope=new D16Scope($);
const maps=["Hangar","Nuclear Plant","Toxin Refinery","Command Control","Phobos Lab","Central Processing","Computer Station","Phobos Anomaly","Military Base"];
const held=new Set(),clips=new Map(),sources=new Map();
const bindings={KeyW:1,ArrowUp:1,KeyS:2,ArrowDown:2,ArrowLeft:4,ArrowRight:8,KeyA:16,KeyD:32,
    ControlLeft:64,ControlRight:64,Mouse0:64,KeyE:128,Space:128,Enter:128,NumpadEnter:128,
    Mouse2:128,ShiftLeft:256,ShiftRight:256,KeyP:4096,Tab:8192,KeyR:32768,Backspace:32768};
const action={F6:1,F9:2,F7:3,F2:4};
let game=original,ac,demo=false,position=0,stopped=false,inspecting=false;
let circuit=false,stopAtShow=false,retired=0;
let route=routes.hangar,returnStopped=false;
let taps=0,command=0,turn=0,acc=0,last=0,second=0,count=0;
const audio=()=>{
    if(!window.AudioContext)return;
    if(!ac)ac=new AudioContext();
    if(ac.state==="suspended")ac.resume();
};
function silence(){
    for(const src of sources.values())src.stop();
    sources.clear();
}
function sound(code){
    if(!ac || ac.state!=="running")return;
    const id=code&63,channel=(code>>8)&3;
    const p=0x6000+4*id,m=game.gpu.mem,n=m[p+2];
    if(!n)return;
    if(!clips.has(id)){
        const start=m[p]|m[p+1]<<16;
        const buffer=ac.createBuffer(1,n,11025),pot=buffer.getChannelData(0);
        for(let i=0;i<n;i++)pot[i]=(bytes[start+i]-128)/512;
        clips.set(id,buffer);
    }
    if(sources.has(channel))sources.get(channel).stop();
    const src=ac.createBufferSource();
    src.buffer=clips.get(id);src.connect(ac.destination);
    sources.set(channel,src);src.start();
}
function status(){
    const level=game.get("level");
    $("episode").textContent=level?"E1M"+level:"G16";
    $("map").textContent=maps[level-1]||"Starting…";
    $("hint").textContent=demo ? "Recording   /   "+position+" of "+route.length+" frames   ·   Space "+(stopped?"resumes":"pauses") :
        game.get("paused") ? "Use the arrows and press Enter to select" :
        document.pointerLockElement ? "Mouse captured   ·   Esc to release" : "Click the picture to turn with the mouse";
    $("cross").style.display=game.get("muted")?"":"none";
    $("waves").style.display=game.get("muted")?"none":"";
    $("sound").setAttribute("aria-pressed",String(!game.get("muted")));
    $("paused").hidden=!stopped;
    $("stop").textContent=stopped?"Resume":"Stop";
    if(!inspecting)return;
    const c=game.cpu,g=game.gpu,hex=G16.hex;
    const [fn,at]=procedures.find(pair=>pair[1]<=c.pc)||["boot",0];
    $("signals").textContent=[
        "PC $"+hex(c.pc)+"    A $"+hex(c.a)+"    X $"+hex(c.x)+"    SP "+c.sp+"    RP "+c.rp+"    "+fn.replace("proc.","")+"+"+(c.pc-at)+"    "+G16.disasm(c.rom,c.pc).join(" "),
        "Frame "+c.ticks+"    "+c.lastSteps.toLocaleString()+" instructions    "+g.count+" segments in view    "+g.traces+" traces",
        "Player  X "+game.get("px")/2+"    Y "+game.get("py")/2+"    Angle "+game.get("ang")+"/1024    Sector "+game.get("psec"),
        "G16   "+cart.rom.length+" / 16384 program words    "+cart.used+" / 4096 data words"
    ].join("\n");
    scope.update(c,stopped);
}
function display(){
    paint.set(game.gpu.rgb);ctx.putImageData(frame,0,0);
    status();
}
function release(){
    held.clear();taps=command=turn=0;
}
function stop(value){
    stopped=value;
    stopAtShow=false;
    release();
    if(value){document.exitPointerLock?.();silence();}
    status();
}
function watch(){
    audio();silence();release();
    stopAtShow=false;
    demo=!demo;
    game=demo?new D16Game(cart,fabric,bytes):original;
    if(demo){
        returnStopped=stopped;
        route=routes[$("recording").value]||routes.hangar;
        if(original.get("muted"))game.set("muted",1);
    }
    position=0;stopped=!demo&&returnStopped;
    $("recording").disabled=demo;
    $("demo").querySelector("span").textContent=demo?"End run":"Watch run";
    $("demo").setAttribute("aria-pressed",String(demo));
    if(demo)advance();else display();
    $("demo").blur();
}
function inputs(){
    let keys=taps;
    for(const code of held)keys|=bindings[code]||0;
    const mouse=Math.min(127,Math.max(-127,Math.round(turn)));
    turn-=mouse;
    return [keys,mouse,command];
}
function advance(single=false){
    if(!game.inFrame){
        let [mask,delta,cmd]=inputs();
        if(demo){
            if(position>=route.length){watch();return;}
            [mask,delta]=route[position++];
            if(cmd!==3)cmd=0;
        }
        game.begin(mask,delta,0,cmd);
        taps=command=0;
    }
    if(single){
        if(!game.step(true,true)){status();return;}
        game.gpu.picture();
    }else if(circuit){
        // Yield to the browser between small groups of instructions. The
        // game keeps the same latched inputs and partially built display
        // list until SHOW, even when the user changes CPU mode midway.
        const deadline=performance.now()+8;
        let n=0;
        for(;;){
            retired++;n++;
            if(game.step(true))break;
            if(game.cpu.halted)throw Error("Unexpected G16 halt");
            if(!(n%64)&&(n>=2048||performance.now()>=deadline)){
                status();return;
            }
        }
        game.gpu.picture();
    }else{
        game.run();
    }
    if(game.get("muted"))silence();else for(const id of game.events)sound(id);
    if(stopAtShow){stopped=true;stopAtShow=false;}
    if(demo&&position===route.length&&route===routes.episode){
        // Keep the last results screen readable until the viewer returns.
        stopped=true;
    }
    count++;display();
}
function loop(now){
    if(!last)last=now;
    if(!second)second=now;
    const dt=Math.min(100,now-last);
    last=now;
    if(!stopped&&!document.hidden&&!$("guide").open){
        if(circuit)advance();
        else{
            acc+=dt;
            if(acc>=50){acc-=50;advance();}
        }
    }
    if(now-second>=1000){
        $("rate").textContent=stopped?"HOLD":circuit?
            Math.round(retired*1000/(now-second)).toLocaleString()+" instr/s":
            Math.round(count*1000/(now-second))+" FPS";
        second=now;count=retired=0;
    }
    requestAnimationFrame(loop);
}
async function mouse(){
    if(document.pointerLockElement){document.exitPointerLock();return;}
    try{await canvas.requestPointerLock();}catch{ $("hint").textContent="Mouse capture unavailable. Use the arrow keys to turn."; }
}
async function fullscreen(){
    if(document.fullscreenElement)return document.exitFullscreen();
    try{await $("screen").requestFullscreen();}catch{ $("hint").textContent="Use the browser's full screen command."; }
}
function down(key){
    if(held.has(key))return;
    held.add(key);
    if(key in bindings)taps|=bindings[key];
    if(/^Digit[1-6]$/.test(key))taps=(taps&~3584)|Number(key[5])<<9;
    if(key in action)command=action[key];
}
window.addEventListener("keydown",e=>{
    if($("guide").open||e.metaKey||e.altKey||["INPUT","SELECT"].includes(e.target.tagName))return;
    const key=e.code;
    if(e.target.tagName==="BUTTON" && (key==="Enter"||key==="Space"))return;
    if(!(key in bindings)&&!(key in action)&&!/^Digit[1-6]$/.test(key)&&key!=="F11"&&key!=="F1")return;
    e.preventDefault();
    if(e.repeat)return;
    audio();
    if(key==="Space"&&demo)stop(!stopped);
    else if(key==="F11")fullscreen();
    else if(key==="F1")mouse();
    else down(key);
});
window.addEventListener("keyup",e=>held.delete(e.code));
window.addEventListener("blur",()=>{release();silence();});
document.addEventListener("visibilitychange",()=>{release();last=0;});
document.addEventListener("pointerlockchange",()=>{release();status();});
document.addEventListener("mousemove",e=>{if(document.pointerLockElement===canvas)turn+=e.movementX*.72;});
canvas.oncontextmenu=e=>e.preventDefault();
canvas.addEventListener("mousedown",e=>{
    e.preventDefault();audio();
    if(stopped){stop(false);return;}
    if(document.pointerLockElement!==canvas){mouse();return;}
    down("Mouse"+e.button);
});
document.addEventListener("mouseup",e=>held.delete("Mouse"+e.button));
$("full").onclick=()=>{audio();fullscreen();$("full").blur();};
$("help").onclick=()=>{release();silence();$("guide").showModal();};
$("close").onclick=()=>{$("guide").close();$("help").blur();};
$("sound").onclick=()=>{audio();command=3;if(stopped)oneFrame();$("sound").blur();};
$("demo").onclick=watch;
$("recording").onchange=()=>$("recording").blur();
$("inspect").onclick=()=>{
    inspecting=!inspecting;
    $("inspector").hidden=!inspecting;
    $("inspect").setAttribute("aria-pressed",String(inspecting));
    $("inspect").blur();
    if(inspecting){status();$("inspector").scrollIntoView({block:"nearest"});}
    else {setCircuit(false);stop(false);}
};
function setCircuit(value){
    circuit=value;
    acc=second=count=retired=0;
    $("circuit").setAttribute("aria-pressed",String(value));
    $("speednote").hidden=!value;
    $("rate").textContent=stopped?"HOLD":circuit?"NAND":"G16";
    status();
}
function oneFrame(){
    // The slow path can take many animation frames. Keep Stop and
    // instruction stepping responsive throughout.
    if(circuit){stopped=false;stopAtShow=true;}
    advance();
}
$("circuit").onclick=()=>{setCircuit(!circuit);$("circuit").blur();};
$("stop").onclick=()=>{stop(!stopped);$("stop").blur();};
$("step").onclick=()=>{stop(true);oneFrame();};
$("single").onclick=()=>{stop(true);advance(true);};
advance();requestAnimationFrame(loop);
})();
