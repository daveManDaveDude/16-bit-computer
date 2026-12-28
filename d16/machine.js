/* G16 with the bare metal cartridge bus. In both the browser and FPGA the CPU
 * owns the inventory, physics, enemies, map changes and all display lists. */
"use strict";
(() => {
const sx=n=>n<<16>>16;
class Game {
    constructor(program,fabric,media,machine=null,fine=false){
        // A docked cartridge gets the existing CPU and the same eight MiB.
        const bytes=machine?new Uint8Array(machine.ram.buffer):new Uint8Array(8*1024*1024);
        if(media)bytes.set(media);
        this.gpu=new D16Raster(bytes,fine);
        this.cpu=machine?machine.cpu:new G16.Computer(program,fabric);
        this.names=program.symbols;
        this.program=program;
        this.mode=0;
        this.ptr=null;
        this.arg=0;
        this.events=[];
        this.cpu.onSound=id=>this.events.push(id);
        this.stats={};
        this.mouse=this.level=this.command=0;
        this.elapsed=1;
        this.inFrame=false;
    }
    get(k,i=0){return sx(this.cpu.ram[this.names[k][0]+i]);}
    set(k,n,i=0){this.cpu.ram[this.names[k][0]+i]=n;}
    out(n){
        this.mode=n;
        this.arg=0;
        if(n===160)this.gpu.load();
        if(n===161)this.gpu.trace();
    }
    put(a){
        const mode=this.mode, g=this.gpu;
        if(mode<64){
            if(this.arg===0)this.ptr=mode*65536+a;
            else {
                g.mem[this.ptr++]=a;
                g.words++;
            }
        } else if(mode>=128 && mode<160)g.r[mode-128+this.arg]=sx(a);
        else if(mode>=256 && mode<=272){
            if(this.arg===0)this.op1=sx(a);
            else this.product=this.op1*sx(a)>>(mode-256);
        } else throw Error("invalid PUT to "+mode);
        this.arg++;
    }
    input(){
        const m=this.mode,g=this.gpu;
        if(m<64){g.words++; return g.mem[this.ptr++];}
        if(m===161)return g.hits;
        if(m>=256 && m<=272)return this.product;
        if(m===512)return this.mouse;
        if(m===513)return this.level;
        if(m===514)return this.command;
        if(m===515)return this.elapsed;
        if(m>=1024&&m<1088)return g.ids[m-1024];
        if(m>=1088&&m<1152)return g.depth[m-1088];
        if(m>=1152&&m<1216)return g.u[m-1152];
        throw Error("invalid INPUT from "+m);
    }
    step(gates=false,timed=false){
        const c=this.cpu,op=c.rom[c.pc];
        // As on the board, an INPUT transfer supplies the auxiliary pins
        // before retirement. In gate mode take every output strobe from
        // the NAND circuit, with the value that was on A before the edge.
        if(op===33)c.aux=this.input()&65535;
        if(gates){
            const value=c.a;
            c.gateStep(timed);
            if(c.fabric.read("out"))this.out(value);
            if(c.fabric.read("put"))this.put(value);
            const show=!!c.fabric.read("show");
            if(show)this.inFrame=false;
            return show;
        }
        if(op===34)this.out(c.a);
        if(op===14)this.put(c.a);
        // A manual step from a completed frame needs the preceding
        // SHOW's settled wires for a real propagation trace.
        if(op===2)c.capture();
        c.step();
        if(op===2)this.inFrame=false;
        return op===2;
    }
    begin(keys=0,mouse=0,level=0,command=0){
        if(this.inFrame)throw Error("G16 inputs already latched for this frame");
        this.inFrame=true;
        this.events.length=0;
        this.mouse=mouse;
        this.level=level;
        this.command=command;
        this.cpu.keys=keys;
        this.gpu.resetStats();
    }
    run(keys=0,mouse=0,level=0,render=true,command=0){
        const c=this.cpu,g=this.gpu;
        if(!this.inFrame)this.begin(keys,mouse,level,command);
        let n=0;
        while(!this.step()){
            if(c.halted||++n>2000000)throw Error("no SHOW at pc "+c.pc);
        }
        if(render)g.picture();
        return g.rgb;
    }
}
globalThis.D16Game=Game;
if(typeof module==="undefined"||!module.exports)return;
const fs=require("fs"),path=require("path");
require("../web/machine.js");
require("./raster.js");
const root=path.resolve(__dirname,"../build/d16");
function game(){
    return new Game(require(root+"/program.json"),require(root+"/fabric.json"),fs.readFileSync(root+"/media.bin"));
}
module.exports=game;
if(require.main===module){
    const d=game(),g=d.gpu;
    const seq=process.argv.slice(2);
    if(!seq.length)seq.push("0");
    let i=0;
    for(const part of seq){
        const [keys,n=1,mouse=0,level=0]=part.split(",").map(Number);
        for(let j=0;j<n;j++) d.run(keys,mouse,j===0?level:0,j+1===n);
        fs.writeFileSync(root+"/frame"+(++i)+".rgba",new Uint8Array(g.rgb.buffer));
        console.log(part,["level","px","py","ang","eye","psec","health","sprites","overlays"].map(k=>k+"="+d.get(k)).join(" "),
            "insns",d.cpu.lastSteps,"visible",g.count,"cross",g.divisions,"visits",g.visits,
            "depth",g.maxDepth,"maxhits",g.maxHits,"overlay",g.overlay,"world",g.world);
    }
}
})();
