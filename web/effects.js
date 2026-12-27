"use strict";
// Integer reference for the eight hardware voices. The browser caches
// the 48 kHz stereo waveforms and starts them only on a G16 SFX write.
G16.effectNames=["Blaster","Shield hit","Explosion","Hull hit","Launch","Nova","Pickup","Signal lost"];
G16.effectPCM=function(id,trace=false) {
    const k=id-1;
    if(!Number.isInteger(k)||k<0||k>7)return null;
    const bits=[12,12,13,14,14,14,13,15][k];
    let pitch=[391468,149000,62000,55000,77000,45500,178000,116000][k];
    const slide=[-88,-29,-6,-3,9,17,47,-3][k];
    const length=1<<bits, left=new Int16Array(length),right=new Int16Array(length);
    let phase=k===5?0:0x400000,noise=0xabc1^(k*0x2492),pole=0;
    const states=trace?{phase:new Uint32Array(length+1),pitch:new Uint32Array(length+1),
                        noise:new Uint16Array(length+1),pole:new Uint16Array(length+1)}:null;
    for(let age=0;age<=length;age++){
        if(states){
            states.phase[age]=phase;states.pitch[age]=pitch;
            states.noise[age]=noise;states.pole[age]=pole;
        }
        if(age===length)break;
        const raw=phase>>>15;
        const triangle=raw<256?raw-128:383-raw;
        let wave=triangle;
        if(k===0)wave>>=1;
        if(k>=1&&k<=3)wave=(pole>>8)+(triangle>>2);
        if(k===5)wave=(phase<<8)>>24;
        const volume=age<32?age*8:255-(age>>>(bits-8));
        const level=wave*volume>>3, soft=level-(level>>2);
        left[age]=k===2||k===5?soft:level;
        right[age]=k===1||k===6?soft:level;
        const v=(noise<<16)>>17;
        pole+=(v-pole)>>(k===1?1:k===2?2:4);
        for(let i=0;i<8;i++){
            const next=(noise>>15^noise>>13^noise>>12^noise>>10)&1;
            noise=(noise*2+next)&65535;
        }
        phase=(phase+pitch)&0xffffff;
        pitch+=slide;
    }
    return {id,left,right,length,rate:48000,states};
};

// A selected effect in isolation, aligned to the beginning of a channel
// status block. Two samples occupy the first packet out of every fifteen.
G16.voicePins=function(pcm,t) {
    const {phase,pitch,noise,pole}=pcm.states;
    return {slot:pcm.id-1,phase:phase[t],pitch:pitch[t],noise:noise[t],pole:pole[t],age:t};
};
G16.packetPins=function(pcm,t,character) {
    const paired=(t&15)<2;
    const first=(t&15)===1?t-1:t;
    return {left:pcm.left[first],right:pcm.right[first],index:first%192,paired:+paired,
            left_1:paired?pcm.left[first+1]:0,right_1:paired?pcm.right[first+1]:0,character,sync:0};
};

G16.VoiceView=class VoiceView {
    constructor(view){
        this.view=view;
        const el=view.input, probes=view.probes, pick=el("effectPick");
        pick.add(new Option("Last event","0"));
        G16.effectNames.forEach((name,i)=>pick.add(new Option(name,i+1)));
        const change=()=>{
            view.last=null;
            view.update(view.isRunning);
        };
        pick.onchange=()=>{probes.voiceId=+pick.value;change();};
        for(const [key,field] of [["sampleNumber","sampleN"],["character","charN"]]){
            el(field).onchange=e=>{
                const input=e.target;
                probes[key]=Math.round(Math.max(0,Math.min(+input.value,+input.max)));
                input.value=probes[key];
                change();
            };
        }
        const canvas=el("samplePlot");
        this.canvas=canvas;
        this.ctx=canvas.getContext("2d");
        const scrub=e=>{
            const n=Math.floor((e.offsetX-18)*probes.pcm.length/(canvas.clientWidth-23));
            probes.sampleNumber=Math.max(0,Math.min(probes.pcm.length-1,n));
            change();
        };
        canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);scrub(e);};
        canvas.onpointermove=e=>{if(canvas.hasPointerCapture(e.pointerId))scrub(e);};
        new ResizeObserver(()=>this.draw()).observe(canvas);
    }
    draw() {
        const cv=this.canvas, c=this.ctx,p=this.view.probes,pcm=p.pcm, el=this.view.input;
        const W=cv.clientWidth,H=cv.clientHeight,ratio=devicePixelRatio||1;
        if(!W||!H||!pcm)return;
        const t=p.sampleNumber;
        el("sampleN").max=pcm.length-1;
        if(document.activeElement!==el("sampleN"))el("sampleN").value=t;
        if(document.activeElement!==el("charN"))el("charN").value=p.character;
        el("sampleTime").textContent=(t/48).toFixed(2)+" ms";
        el("effectPick").options[0].text=(this.view.cpu.sound?"Last":"Default")+" · "+
            G16.effectNames[this.view.cpu.sound-1>=0&&this.view.cpu.sound<=8?this.view.cpu.sound-1:0];
        cv.setAttribute("aria-label",G16.effectNames[pcm.id-1]+", sample "+t+", left "+pcm.left[t]+", right "+pcm.right[t]);
        if(pcm===this.shown&&t===this.time&&cv.width===Math.round(W*ratio)&&cv.height===Math.round(H*ratio))return;
        this.shown=pcm;this.time=t;
        cv.width=Math.round(W*ratio);cv.height=Math.round(H*ratio);
        c.setTransform(ratio,0,0,ratio,0,0);
        const width=W-23;
        c.font="11px Consolas, monospace";c.textBaseline="middle";
        for(let n=0;n<2;n++){
            const data=n?pcm.right:pcm.left, centre=H*(.25+.5*n);
            c.fillStyle="#35404b";c.fillRect(18,centre,width,1);
            c.fillStyle=n?"#9cbff6":"#67dfbd";c.fillText(n?"R":"L",6,centre);
            // Keep the peak excursions in each column even for a burst of
            // noise or for a voice longer than the width of the canvas.
            for(let x=0;x<width;x++){
                const start=Math.floor(x*data.length/width);
                const end=Math.floor((x+1)*data.length/width);
                let hi=data[start],lo=hi;
                for(let i=start+1;i<end;i++){hi=Math.max(hi,data[i]);lo=Math.min(lo,data[i]);}
                c.fillRect(x+18,centre-hi/230,1,1+(hi-lo)/230);
            }
        }
        c.fillStyle="#ffb176";c.fillRect(18+width*t/pcm.length,3,1.5,H-6);
    }
};
