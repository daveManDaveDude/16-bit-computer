"use strict";
// Hardware model for the Beacon 2 machine. The desktop, compiler, game and
// every user program execute on G16. This file implements their ports.
(() => {
const WORDS=4194304;
const fileAddress=i=>0x20000+8192*i;
const text=(ram,base,n)=>{
    let t="";
    for(let i=0;i<n&&ram[base+i];i++)t+=String.fromCharCode(ram[base+i]);
    return t;
};
function valid(name,body) {
    return /^[a-zA-Z0-9_-]{1,19}\.(gl|txt)$/i.test(name) &&
        !/^(con|prn|aux|nul|com[0-9]|lpt[0-9])\./i.test(name) &&
        body.length<=8159 && body.split("\n").length<=512 && !/[^\x20-\x7e\n]/.test(body);
}
function address(page,n) {
    if(page<32 && n<8192)return 0x80000+(page<<13)+n;
    if(page>=32 && page<=54)return (page-16)*65536+n;
    if(page>=64 && page<192 && (n&0xb000)===0)
        return 0x300000+((page-64)<<13)+((n&0x4000)>>2)+(n&4095);
    if(page>=200 && page<=207)return (page-160)*65536+n;
    if(page===255)return 0x270000+n;
    throw Error("Outside Forge workspace "+page+" / "+n);
}
function powerOn(ram){
    // The same address-dependent test as rtl/memcheck.v. The two 16-bit
    // words of each doubleword share one physical SDRAM address.
    const memory=new Uint32Array(ram.buffer);
    const pattern=i=>(((i<<21)|i)^0xa53cf06d)>>>0;
    for(let i=0;i<memory.length;i++)memory[i]=pattern(i);
    for(let i=0;i<memory.length;i++)if(memory[i]!==pattern(i))throw Error("RAM failed at "+i);
    memory.fill(0);
}
class Beacon {
    constructor(data,net,drive,options={}) {
        this.data=data;
        this.ram=new Uint16Array(WORDS);
        powerOn(this.ram);
        this.screen=new Uint16Array(5120);
        this.back=new Uint16Array(5120);
        this.cpu=new G16.Computer(data,net);
        this.cpu.onSound=v=>{if(!(this.settings&8))this.sound?.(v);};
        this.mode=0;
        this.settings=0;
        this.clock=65535;
        this.saveState=0;
        this.lastOut=this.outValid=this.stopped=0;
        this.mounted=0;
        this.connected=options.connected!==false;
        this.booting=options.mount===false;
        this.progress=0;
        this.gameVisible=false;
        this.ram.set(this.cpu.rom);
        if(this.booting){
            this.cpu.rom.fill(1);
            this.cpu.rom.set(data.boot);
        }
        this.inspect=options.inspect;
        this.engine=options.engine||"isa";
        if(this.engine==="timed")this.cpu.reset(true);
        this.resetBus();
        this.cycleCost=0;
        this.total=0;
        this.start=0;
        this.drive=drive||{files:Object.entries(data.files),save:()=>true};
        this.mx=this.my=65535;
        this.character=this.buttons=0;
        this.guestChar=this.guestAux=0;
        if(options.mount!==false)this.mount();
    }
    resetBus(){
        this.ext=0;
        this.cmd=this.cursor=this.fw=this.fh=0;
    }
    mount(){
        const d=this.drive;
        if(d.files.length>8)throw Error("Eight files fit on the disc");
        const put=(a,s)=>this.ram.set(Array.from(s,c=>c.charCodeAt(0)),a);
        // The same disk images and packing as the physical USB bridge.
        this.ram.fill(1,0x6000,0xa000);
        this.ram.set(this.data.forge,0x6000);
        this.ram.set(this.data.game.rom,0x8000);
        for(const [base,art] of [[0xc000,this.data.game.art.sky],[0x10000,this.data.art.wallpaper]]){
            for(let i=0;i<57600;i+=4)
                this.ram[base+(i>>2)]=art[i]|art[i+1]<<4|art[i+2]<<8|art[i+3]<<12;
        }
        this.ram.fill(0,0x20000,0x30000);
        if(new Set(d.files.map(([name])=>name.toLowerCase())).size!==d.files.length)
            throw Error("Duplicate name on disc");
        d.files.forEach(([name,body],i)=>{
            if(!valid(name,body))throw Error("Invalid file "+name);
            const a=fileAddress(i);
            this.ram[a]=body.length+1;
            put(a+1,name);
            put(a+32,body);
        });
        this.mounted=1;
    }
    save(slot){
        const a=0x14000;
        const name=text(this.ram,a+1,24);
        const body=text(this.ram,a+32,this.ram[a]-1);
        this.saveState=3;
        if(slot<0||slot>=8||!valid(name,body))return;
        const next=this.drive.files.slice();
        if(slot>next.length||next.some(([n],i)=>i!==slot&&n.toLowerCase()===name.toLowerCase())||
                (slot<next.length&&next[slot][0]!==name))return;
        next[slot]=[name,body];
        if(this.drive.save(next)){
            this.drive.files=next;
            this.saveState=2;
        }
    }
    snapshot(x=65535,y=65535,buttons=0,character=0){
        this.mx=x;this.my=y;this.buttons=buttons;
        this.character=character;
        const c=this.cpu;
        if(this.mode===0)c.keys=buttons;
        else if(this.mode>=2){
            const point=x<1280&&y<720?1+(y>>2)*320+(x>>2):0;
            c.keys=(point<<8&65535)|buttons;
            if((c.output&256)&&character){
                const k=character&127;
                const code=k>=97&&k<=122?k-32:k;
                if(code===8||code===13||code>=32&&code<96)
                    this.guestChar=(~this.guestChar&128)|code;
            }
            this.guestAux=this.guestChar|(point&65280);
        }
    }
    read(){
        if(this.ext===2){
            this.ext=0;
            return this.ram[this.index];
        }
        // The processor's AUX input also carries individual SDRAM reads.
        // Its most recent value is independent of the latched guest input.
        if(this.mode>=2)return this.guestAux;
        switch(this.cmd){
        case 1:return this.mx;
        case 2:return this.my;
        case 3:return this.character;
        case 4:return this.mounted;
        case 5:return this.lastOut;
        case 6:return this.saveState;
        case 7:return this.clock;
        case 8:return 0;
        case 9:return this.outValid;
        case 10:return this.stopped;
        case 11:return this.drive.settings||0;
        case 12:return +this.connected;
        case 13:return this.progress;
        default:return 0;
        }
    }
    send(v,previous){
        const heap=this.mode===2&&(v&0xfff0)===0x7e00;
        if(this.mode>=2&&(heap||this.ext))this.cpu.output=previous;
        if(this.ext===1){
            this.index=this.mode===1?address(this.bank,v):(this.bank<<16)+v;
            this.ext=2;
            this.cycleCost+=7;
        }else if(this.ext===2){
            this.ram[this.index]=v;
            this.ext=0;
            this.cycleCost+=7;
        }else if(heap){
            this.bank=48+(v&15);
            this.ext=1;
        }else if(this.mode>=2){
            this.lastOut=v;
            this.outValid=1;
        }else if(this.mode===1 || (v&0xffc0)===4096){
            this.bank=v&255;
            this.ext=1;
        }else if((v&0xe000)===0x8000){
            this.cursor=v&8191;
        }else if((v&0xe000)===0xa000){
            this.fw=(v&127)+1;
            this.fh=(v>>7&63)+1;
        }else if((v&0xffc0)===0xc000){
            this.settings=v&63;
        }else if((v&0xfff0)===0x3000){
            if(v&15)this.save((v&15)-1);
            else this.saveState=0;
        }else if((v&0xfffc)===0x2000){
            this.enter(v&3);
        }else this.cmd=v;
    }
    put(v){
        if(this.fh){
            if((this.cursor&127)+this.fw>128||(this.cursor>>7)+this.fh>40)
                throw Error("Invalid G16 fill "+[this.cursor,this.fw,this.fh]);
            for(let i=0;i<this.fh;i++){
                const pos=this.cursor+128*i;
                this.back.fill(v,pos,pos+this.fw);
            }
            this.cycleCost+=this.fw*this.fh;
            this.fw=this.fh=0;
        }else{
            if(this.cursor>=5120)throw Error("Invalid G16 display address");
            this.back[this.cursor++]=v;
        }
    }
    enter(mode){
        const c=this.cpu,r=this.ram;
        if(mode){
            if(!this.mounted)throw Error("No system disc");
            r.set(c.ram,0x4000);
            if(mode===1)r.fill(0,0x100000);
            if(mode===2)r.fill(0,0x300000);
            this.lastOut=this.outValid=this.stopped=this.guestChar=this.guestAux=0;
        }
        const base=[0,0x6000,0x280000,0x8000][mode];
        const size=[16384,this.data.forge.length,r[0x270000],this.data.game.rom.length][mode];
        c.rom.fill(1);
        c.rom.set(r.subarray(base,base+size));
        c.reset(this.engine==="timed");
        if(!mode)c.ram.set(r.subarray(0x4000,0x5000));
        this.mode=mode;
        // The physical CPU samples these ports only at a page swap.
        // Never pass the triggering keystroke through an application reset.
        this.character=this.buttons=0;
        this.mx=this.my=65535;
        this.booting=false;
        this.start=this.total;
        this.resetBus();
    }
    stop(){
        if(this.mode){
            if(this.mode===1)this.ram[0x270002]=255;
            this.enter(0);this.stopped=1;
        }
    }
    // Bounded slices also allow a program with no SHOWs to be stopped.
    advance(budget=150000){
        const c=this.cpu;
        for(let n=0;n<budget;n++){
            const ir=c.rom[c.pc],a=c.a,previous=c.output;
            if(ir===33)c.aux=this.read();
            if(this.inspect)this.inspect(this,ir,a);
            this.total++;
            this.cycleCost+=3;
            if(this.engine==="isa")c.step();else c.gateStep(this.engine==="timed");
            if(ir===34)this.send(a,previous);
            else if(ir===14&&!this.mode)this.put(a);
            else if(ir===2){
                this.gameVisible=this.mode>=2;
                if(!this.mode)[this.screen,this.back]=[this.back,this.screen];
                this.lastCost=this.cycleCost;
                this.cycleCost=0;
                return true;
            }else if(c.halted){
                if(!this.mode)throw Error("Beacon unexpectedly halted");
                this.enter(0);
            }
        }
        return false;
    }
    frame(x,y,buttons,character){
        this.snapshot(x,y,buttons,character);
        for(let i=0;i<500;i++)if(this.advance())return this.screen;
        throw Error("Program is still running. Use F12 to return.");
    }
    // A suspended editor still owns its document while Forge or an app runs.
    editorValue(name){
        const offset=this.data.symbols[name][0];
        return this.mode?this.ram[0x4000+offset]:this.cpu.ram[offset];
    }
    document(){
        const id=this.editorValue("current"),n=this.editorValue("length"),p=this.editorValue("caret");
        const name=this.drive.files[id-1]?.[0]||"Untitled.gl";
        const bytes=new Uint8Array(n);
        for(let i=0;i<n;i++)bytes[i]=this.ram[0x30000+i+(i<p?0:8192-n)];
        return {name,bytes};
    }
    value(name){
        return this.cpu.ram[this.data.symbols[name][0]];
    }
}
G16.Beacon=Beacon;
G16.validDocument=valid;
})();
