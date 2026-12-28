"use strict";
// Browser front end for the optional private simulator. It uses the same
// game command words as the UART and never opens a serial connection.
G16.dockInput=function(canvas,soundOn,tell,context){
    const held=new Set(),clips=new Map(),sources=new Map();
    const bindings={KeyW:1,ArrowUp:1,KeyS:2,ArrowDown:2,ArrowLeft:4,ArrowRight:8,KeyA:16,KeyD:32,
        ControlLeft:64,ControlRight:64,Mouse0:64,KeyE:128,Space:128,Enter:128,NumpadEnter:128,
        Mouse2:128,ShiftLeft:256,ShiftRight:256,KeyP:4096,Tab:8192,KeyR:32768,Backspace:32768};
    const actions={F6:1,F9:2,F7:3,F2:4,F8:5,F12:5};
    let playing=false,turn=0,taps=0,command=0;
    function silence(){
        for(const source of sources.values())source.stop();
        sources.clear();
    }
    function clear(){
        held.clear();
        turn=taps=command=0;
    }
    function press(code){
        if(held.has(code))return;
        held.add(code);
        taps|=bindings[code]||0;
        if(actions[code]&&command!==5)command=actions[code];
        if(/^Digit[1-6]$/.test(code))taps=(taps&~3584)|(+code[5]<<9);
    }
    function capture(){
        const help=()=>tell("Mouse capture is unavailable. Use the arrow keys to turn.");
        if(!canvas.requestPointerLock){help();return;}
        try{canvas.requestPointerLock()?.catch(help);}catch{help();}
    }
    window.addEventListener("keydown",e=>{
        if(!playing||e.altKey||e.metaKey||e.code==="F11")return;
        e.stopImmediatePropagation();
        if(e.code==="Escape"){
            if(document.pointerLockElement===canvas)document.exitPointerLock();
            return;
        }
        e.preventDefault();
        if(e.repeat)return;
        soundOn();
        if(e.code==="F1")capture();else press(e.code);
    },true);
    window.addEventListener("keyup",e=>held.delete(e.code));
    window.addEventListener("blur",clear);
    canvas.addEventListener("pointerdown",e=>{
        if(!playing)return;
        e.stopImmediatePropagation();e.preventDefault();canvas.focus();soundOn();
        if(document.pointerLockElement!==canvas)capture();
        else press("Mouse"+e.button);
    },true);
    window.addEventListener("pointerup",e=>{
        if(!playing)return;
        e.stopImmediatePropagation();
        held.delete("Mouse"+e.button);
    },true);
    document.addEventListener("mousemove",e=>{
        if(playing&&document.pointerLockElement===canvas)turn+=e.movementX;
    });
    document.addEventListener("pointerlockchange",()=>{
        if(document.pointerLockElement!==canvas){
            held.delete("Mouse0");held.delete("Mouse2");
            turn=0;
        }else if(!playing)document.exitPointerLock();
    });
    return {
        launchKey:BEACON.slot.key,
        switchTo(b){
            playing=!!b.cartridge;
            clear();silence();
            if(!playing&&document.pointerLockElement===canvas)document.exitPointerLock();
        },
        input(b){
            let keys=taps;
            for(const code of held)keys|=bindings[code]||0;
            const dx=Math.max(-127,Math.min(127,Math.round(turn*.72)));
            b.nextInput=[keys,dx,0,command];
            turn=taps=command=0;
        },
        sounds(b){
            const ac=context(),game=b.cartridge;
            if(game.get("muted")){silence();return;}
            if(!ac||ac.state!=="running")return;
            for(const code of game.events){
                const id=code&63,ch=code>>8&3;
                if(!clips.has(id)){
                    const p=0x6000+4*id,m=game.gpu.mem,n=m[p+2];
                    if(!n)continue;
                    const start=m[p]|m[p+1]<<16;
                    const buffer=ac.createBuffer(1,n,11025),data=buffer.getChannelData(0);
                    for(let i=0;i<n;i++)data[i]=(game.gpu.bytes[start+i]-128)/512;
                    clips.set(id,buffer);
                }
                sources.get(ch)?.stop();
                const src=ac.createBufferSource();
                src.buffer=clips.get(id);
                src.connect(ac.destination);
                sources.set(ch,src);
                src.start();
            }
        }
    };
};
