/* G16. The browser implementation has no game rules. Every visible object
   comes from PUT instructions in the cartridge being inspected. */
"use strict";
(() => {
const SYS = ("nop halt show push pop tax txa ret neg inv not keys ticks read put sfx " +
             "add sub and or xor shl shr eq ne lt le gt ge ult ugt sar lit input out jmpa incx decx").split(" ");
const groups = ["","ldi","ld","st","ldx","stx","addi","jz"];
const signed = n => (n << 16) >> 16;
const hex = (n, digits=4) => (n >>> 0).toString(16).padStart(digits,"0").toUpperCase();
function disasm(rom,pc) {
    const word=rom[pc], grp=word>>>12, imm=word&4095;
    const offset=(imm<<20)>>20;
    if (!grp) return [SYS[word] || ".word", word===32 ? "$"+hex(rom[(pc+1)&16383]) :
                         word>=SYS.length ? "$"+hex(word) : ""];
    if (grp>=8) return [grp>=12 ? "call" : "jmp","$"+hex(word&16383)];
    if (grp===6) return ["addi",String(offset)];
    if (grp===7) return ["jz","$"+hex((pc+1+offset)&16383)];
    return [groups[grp],grp===1 ? String(imm) : "$"+hex(imm,3)];
}

class Fabric {
    constructor(net) {
        this.net=net;
        this.start=net.start;
        this.size=this.start+net.gates.length;
        this.values=new Uint8Array(this.size);
        this.values[1]=1;
        this.marked=new Uint32Array(this.size);
        this.time=0;
        // A full ROM read column has more than 65,536 wires.
        const Index=this.size>65536?Uint32Array:Uint16Array;
        this.parents=new Index(net.gates.length*2);
        for(let i=0;i<net.gates.length;i++){
            this.parents[i*2]=net.gates[i][0];this.parents[i*2+1]=net.gates[i][1];
        }
        this.loads=Array.from({length:this.size},()=>[]);
        this.names=new Map();
        for (const [name,bus] of Object.entries(net.names)) {
            bus.forEach((wire,i)=>{
                if (wire>1 && !this.names.has(wire))
                    this.names.set(wire,bus.length===1?name:name+"["+i+"]");
            });
        }
        net.gates.forEach(([p,q],i)=>{
            this.loads[p].push(i+net.start);
            if (p!==q) this.loads[q].push(i+net.start);
        });
        this.regions=Object.entries(net.regions).reverse();
    }
    region(w) {return this.regions.find(r=>w>=r[1])?.[0] || "Input";}
    read(name, v=this.values) {
        const bus=this.net.names[name];
        let word=0;
        for(let i=bus.length-1;i>=0;i--) word=word*2+v[bus[i]];
        return word;
    }
    set(name, word) {
        const bus=this.net.inputs[name], v=this.values;
        for(let i=0;i<bus.length;i++) v[bus[i]]=word>>>i&1;
    }
    settle(from,to) {
        const v=this.values, p=this.parents, base=this.start;
        for(let i=from;i<to;i++) v[base+i]=1 ^ (v[p[i+i]] & v[p[i+i+1]]);
    }
    evaluate(cpu) {
        for(const k of ["a","x","pc","sp","rp","ticks","keys","aux"]) this.set(k,cpu[k]);
        this.set("ir",cpu.rom[cpu.pc]);
        this.settle(0,this.net.cut);
        this.set("ram",cpu.ram[this.read("address")]);
        this.set("rom",cpu.rom[this.read("code_address")]);
        this.set("left",cpu.stack[this.read("stack_index")]);
        this.set("link",cpu.returns[this.read("return_index")]);
        this.settle(this.net.cut,this.net.gates.length);
        return this.values;
    }
    drive(inputs) {
        for(const [name,value] of Object.entries(inputs))this.set(name,value);
        this.settle(0,this.net.gates.length);
        return this.values.slice();
    }
    // Unit propagation delay with simultaneous event application. Keep
    // reconverging pulses visible even when the final output hasn't changed.
    events(before, after) {
        const changes=[];
        for(let i=2;i<this.start;i++) if (before[i]!==after[i]) changes.push(i);
        return this.propagate(before.slice(),changes);
    }
    propagate(state,changes) {
        const result=[],marked=this.marked;
        while(changes.length) {
            if(result.length>this.size+1)throw Error("Unstable feedback");
            result.push(changes);
            if(++this.time>0xffffffff){marked.fill(0);this.time=1;}
            const next=[];
            for(const w of changes) state[w]^=1;
            for(const w of changes) for(const g of this.loads[w]) {
                if(marked[g]===this.time) continue;
                marked[g]=this.time;
                const j=(g-this.start)*2;
                if(state[g] !== (1 ^ (state[this.parents[j]] & state[this.parents[j+1]]))) next.push(g);
            }
            changes=next;
        }
        return result;
    }
    // Settle one group of pins completely before driving the next. Memory
    // responses cannot race ahead of the instruction that requested them.
    trace(before, stages) {
        const events=[], phases=[], current=before.slice();
        for(const [label,drive] of stages) {
            const inputs=typeof drive==="function"?drive(current):drive;
            const changes=[];
            for(const [name,word] of Object.entries(inputs)) {
                const pins=this.net.inputs[name];
                for(let i=0;i<pins.length;i++)if(current[pins[i]]!==((word>>>i)&1))changes.push(pins[i]);
            }
            const steps=this.propagate(current,changes);
            if(!steps.length)continue;
            phases.push({label,at:events.length+1});
            for(const changed of steps)events.push(changed);
        }
        return {before,events,phases,current};
    }
    instructionTrace(before, after) {
        const pins=names=>Object.fromEntries(names.map(k=>[k,this.read(k,after)]));
        return this.trace(before,[
            ["Registers",pins(["pc","a","x","sp","rp","ticks","keys","aux"])],
            ["Fetch",pins(["ir"])],
            ["Operands",pins(["ram","rom","left","link"])]
        ]);
    }
    timedInstruction(before,cpu) {
        const {pc,a,x,sp,rp,ticks,keys,aux}=cpu;
        // Each response depends on the preceding stage's settled pins.
        // No precomputed CPU result or final wire vector is available.
        return this.trace(before,[
            ["Registers",{pc,a,x,sp,rp,ticks,keys,aux}],
            ["Fetch",v=>({ir:cpu.rom[this.read("pc",v)]})],
            ["Operands",v=>({
                ram:cpu.ram[this.read("address",v)],
                rom:cpu.rom[this.read("code_address",v)],
                left:cpu.stack[this.read("stack_index",v)],
                link:cpu.returns[this.read("return_index",v)]
            })]
        ]);
    }
    storage(old,data,enabled=true) {
        // Each invocation starts from a stable stored word. During the
        // write itself the cross-coupled NANDs advance by events only.
        this.set("load",0);this.set("transfer",0);this.set("enable",0);this.set("data",old);
        for(const k of ["master","q"]) {
            this.net.names[k].forEach((pin,i)=>this.values[pin]=(old>>>i)&1);
            this.net.names[k+"_bar"].forEach((pin,i)=>this.values[pin]=1^((old>>>i)&1));
        }
        this.settle(0,this.net.gates.length);
        const trace=this.trace(this.values.slice(),[
            ["Data",{data,enable:+enabled}],["Load",{load:1}],["Hold",{load:0}],
            ["Transfer",{transfer:1}],["Close",{transfer:0}]
        ]);
        this.values.set(trace.current);
        return trace;
    }
    // Look for pulses within a single settling interval. Two legitimate
    // changes in successive clock phases are not a combinational hazard.
    pulses({events,phases=[]}) {
        const found=[],seen=new Int32Array(this.size);
        let phase=0;
        for(let t=1;t<=events.length;t++) {
            if(phases[phase]?.at===t){seen.fill(0);phase++;}
            for(const w of events[t-1]) {
                if(w<this.start)continue;
                if(seen[w]>0) found.push({wire:w,start:seen[w],end:t});
                seen[w]=t;
            }
        }
        return found.sort((a,b)=>(b.end-b.start)-(a.end-a.start));
    }
}

// 16 independent NAND pairs packed into each JS word. The first latch
// closes before the second opens, so no data can race through both.
function latch(q,d) {
    const s=65535^(d&65535),r=65535^(s&65535);
    let complement=65535^q;
    for(let i=0;i<2;i++) {
        const next=65535^(s&complement);
        complement=65535^(r&q);q=next;
    }
    return q;
}
function clockWord(q,d) {return latch(q,latch(q,d));}

class Computer {
    constructor(cart, net) {
        this.rom=new Uint16Array(16384).fill(1);
        this.rom.set(cart.rom);
        this.ram=new Uint16Array(4096);
        this.priorRam=new Uint16Array(4096);
        this.written=new Uint8Array(4096);
        this.stack=new Uint16Array(32);
        this.returns=new Uint16Array(32);
        this.priorStack=new Uint16Array(32);
        this.priorReturns=new Uint16Array(32);
        this.stackWritten=new Uint8Array(32);
        this.returnsWritten=new Uint8Array(32);
        this.fabric=new Fabric(net);
        this.timedWord=(old,data)=>{
            const cell=this.cell??=new Fabric(net.parts.cells);
            cell.storage(old,data);
            return cell.read("q");
        };
        this.stats=new Uint32Array(16);
        this.onSound=null;
        this.reset();
    }
    reset(timed=false) {
        this.a=this.x=this.pc=this.sp=this.rp=this.ticks=this.keys=this.aux=0;
        this.steps=this.lastSteps=this.output=this.sound=this.lastWrite=this.mode=0;
        this.halted=false;
        this.front=[]; this.back=[];
        this.ram.fill(0); this.stack.fill(0); this.returns.fill(0); this.stats.fill(0);
        this.priorRam.fill(0);this.written.fill(0);
        this.priorStack.fill(0);this.stackWritten.fill(0);
        this.priorReturns.fill(0);this.returnsWritten.fill(0);
        this.tailStep=-2;
        this.start=0;
        this.timedTrace=null;
        if(timed) {
            // Establish the quiescent circuit before reset is released.
            this.fabric.values.fill(0);
            this.fabric.values[1]=1;
            this.previous=this.fabric.drive({});
            this.timedTrace=this.fabric.timedInstruction(this.previous,this);
            this.fabric.values.set(this.timedTrace.current);
            this.sample=this.fabric.values.slice();
        } else {
            this.sample=this.fabric.evaluate(this).slice();
            this.previous=this.sample.slice();
        }
        this.captureId=(this.captureId||0)+1;
    }
    capture(pausing=false,timed=false) {
        // Reuse two buffers. Live gate execution can sample over 100,000
        // instructions per second, each with thousands of individual wires.
        const buffer=this.previous;
        this.previous=this.sample;
        if(pausing && this.tailStep===this.steps-1 && this.tail)
            this.previous.set(this.tail);
        this.fabric.values=buffer;
        if(timed) {
            this.timedTrace=this.fabric.timedInstruction(this.previous,this);
            buffer.set(this.timedTrace.current);
            this.sample=buffer;
        } else {
            this.timedTrace=null;
            this.sample=this.fabric.evaluate(this);
        }
        this.captureId++;
    }
    saveTail(source=this) {
        // Retain a separate sample at a frame end, halt or breakpoint so a
        // manual pause has the real predecessor even in instruction mode.
        this.tail??=new Uint8Array(this.sample.length);
        this.tail[1]=1; // A fresh netlist buffer needs the VCC pin too.
        const hw=this.fabric,old=hw.values;
        hw.values=this.tail;
        hw.evaluate(source);
        if(source!==this && hw.read("store")) {
            hw.set("ram",this.priorRam[hw.read("address")]);
            hw.settle(hw.net.cut,hw.net.gates.length);
        }
        hw.values=old;
        this.tailStep=source.steps;
    }
    show(clock=null) {
        this.front=this.back; this.back=[];
        this.mode=this.output&3;
        const tick=(this.ticks+1)&65535;
        this.ticks=clock?clock(this.ticks,tick):tick;
        this.lastSteps=this.steps-this.start;
        this.start=this.steps;
    }
    write(address,value) {
        this.priorRam[address]=this.ram[address];
        this.written[address]=1;
        this.ram[address]=value;
        this.lastWrite=address;
    }
    sendAudio(value) {
        this.sound=value;
        if(this.onSound) this.onSound(value);
    }
    gateStep(timed=false) {
        if(this.halted) return;
        this.capture(false,timed);
        const net=this.fabric;
        const clock=timed?this.timedWord:clockWord;
        this.steps++;
        this.stats[this.rom[this.pc]>>>12]++;
        if(net.read("push")) {
            this.priorStack[this.sp]=this.stack[this.sp];this.stackWritten[this.sp]=1;
            this.stack[this.sp]=clock(this.stack[this.sp],this.a);
        }
        if(net.read("call")) {
            this.priorReturns[this.rp]=this.returns[this.rp];this.returnsWritten[this.rp]=1;
            this.returns[this.rp]=clock(this.returns[this.rp],net.read("seq"));
        }
        if(net.read("store")) {
            const addr=net.read("address");
            this.write(addr,clock(this.ram[addr],this.a));
        }
        if(net.read("show")) this.show(clock);
        if(net.read("sfx")) this.sendAudio(clock(this.sound,this.a));
        if(net.read("put")&&this.back.length<510) this.back.push(clock(0,this.a));
        if(net.read("out")) this.output=clock(this.output,this.a);
        if(net.read("halt")) this.halted=!!clock(0,1);
        this.a=clock(this.a,net.read("next_a")); this.x=clock(this.x,net.read("next_x"));
        this.pc=clock(this.pc,net.read("next_pc"));
        this.sp=clock(this.sp,net.read("next_sp")); this.rp=clock(this.rp,net.read("next_rp"));
    }
    step() {
        if(this.halted) return;
        const ir=this.rom[this.pc], grp=ir>>>12, imm=ir&4095, off=(ir<<20)>>20;
        let pc=this.pc+1, a=this.a;
        this.steps++; this.stats[grp]++;
        switch(grp) {
        case 0:
            if(ir>=16 && ir<32) {
                this.sp=(this.sp-1)&31;
                const l=this.stack[this.sp];
                switch(ir) {
                case 16:a=l+a;break;
                case 17:a=l-a;break;
                case 18:a=l&a;break;
                case 19:a=l|a;break;
                case 20:a=l^a;break;
                case 21:a=l<<(a&15);break;
                case 22:a=l>>>(a&15);break;
                case 23:a=+(l===a);break;
                case 24:a=+(l!==a);break;
                case 25:a=+(signed(l)<signed(a));break;
                case 26:a=+(signed(l)<=signed(a));break;
                case 27:a=+(signed(l)>signed(a));break;
                case 28:a=+(signed(l)>=signed(a));break;
                case 29:a=+(l<a);break;
                case 30:a=+(l>a);break;
                case 31:a=signed(l)>>(a&15);break;
                }
            } else switch(ir) {
            case 1:this.halted=true;break;
            case 2:this.show();break;
            case 3:
                this.priorStack[this.sp]=this.stack[this.sp];this.stackWritten[this.sp]=1;
                this.stack[this.sp]=a;this.sp=(this.sp+1)&31;break;
            case 4:this.sp=(this.sp-1)&31;a=this.stack[this.sp];break;
            case 5:this.x=a;break;
            case 6:a=this.x;break;
            case 7:this.rp=(this.rp-1)&31;pc=this.returns[this.rp];break;
            case 8:a=-a;break;
            case 9:a=~a;break;
            case 10:a=+(a===0);break;
            case 11:a=this.keys;break;
            case 12:a=this.ticks;break;
            case 13:a=this.rom[a&16383];break;
            case 14:if(this.back.length<510) this.back.push(a);break;
            case 15:this.sendAudio(a);break;
            case 32:a=this.rom[pc&16383];pc++;break;
            case 33:a=this.aux;break;
            case 34:this.output=a;break;
            case 35:pc=a;break;
            case 36:this.x=(this.x+1)&65535;break;
            case 37:this.x=(this.x-1)&65535;break;
            }
            break;
        case 1:a=imm;break;
        case 2:a=this.ram[imm];break;
        case 3:this.write(imm,a);break;
        case 4:a=this.ram[(this.x+imm)&4095];break;
        case 5:this.write((this.x+imm)&4095,a);break;
        case 6:a+=off;break;
        case 7:if(a===0)pc+=off;break;
        default:
            if(grp>=12) {
                this.priorReturns[this.rp]=this.returns[this.rp];this.returnsWritten[this.rp]=1;
                this.returns[this.rp]=pc&16383;
                this.rp=(this.rp+1)&31;
            }
            pc=ir;
        }
        this.a=a&65535;
        this.pc=pc&16383;
    }
    frame(keys=0, breaks=null, skipFirst=false) {
        this.keys=keys;
        const tick=this.ticks;
        // In fast mode probe two adjacent instructions at a rotating position.
        // A debugger halt instead presents the exact next instruction.
        const sampleAt=Math.floor(this.lastSteps*((tick*233)%997)/997);
        // When breakpoints are armed keep just the previous registers.
        // PUSH and CALL write the next free slot, never the sampled top.
        const last=breaks?.size?Object.create(this):null;
        let n=0;
        while(!this.halted && this.ticks===tick) {
            if(last) {
                if((n||!skipFirst) && breaks.has(this.pc)) {
                    if(n)this.saveTail(last);
                    return false;
                }
                last.a=this.a;last.x=this.x;last.pc=this.pc;last.steps=this.steps;
                last.sp=this.sp;last.rp=this.rp;
            }
            if(n===sampleAt || n===sampleAt+1) this.capture();
            if(this.rom[this.pc]===2||this.rom[this.pc]===1)this.saveTail();
            this.step();
            if(++n>=150000 && !this.halted && this.ticks===tick) throw Error("No SHOW or HALT within 150,000 instructions");
        }
        return true;
    }
}

class Display {
    constructor(art) {
        this.tiles=new Uint8Array(art.tiles);
        this.pens=new Uint16Array(art.pens);
        this.frame=new Uint16Array(320*180);
        this.index=new Uint8Array(320*180);
        this.object=new Int16Array(320*180);
        this.skies=Array.from({length:4},(_,m)=>Uint16Array.from(art.sky,(index,i)=>{
            let c=art.raster[(Math.floor(i/1280)<<4)+index];
            if(m&2)c=(c&31)<<11|(c&2016)|(c>>>11);
            return m&1?(c>>>1)&0x7bef:c;
        }));
        this.lookup=Uint32Array.from({length:65536},(_,c)=>{
            const r=c>>>11,g=(c>>>5)&63,b=c&31;
            return (0xff000000 | (b<<19) | (b<<14&0x070000) | g<<10 | (g>>>4)<<8 | (r<<3) | (r>>>2))>>>0;
        });
    }
    render(words,mode) {
        if(this.renderer)return this.renderer.render(words,mode);
        const p=this.frame, tiles=this.tiles;
        p.set(this.skies[mode&3]);
        this.index.fill(0);this.object.fill(-1);
        for(let i=0;i+1<words.length;i+=2) {
            const pos=words[i], attr=words[i+1], x=pos&511, y=attr&255, tile=pos>>>9, ink=(attr>>>8)&15;
            const rect=attr&32768, scale=!rect&&((attr&16384)!==0)?1:0;
            const size=tile>=64?8:16, w=rect?tile+1:size<<scale, h=rect?((attr>>>12)&7)+1:w;
            for(let dy=0;dy<h;dy++) {
                const row=(y+dy)&255;
                if(row>=180) continue;
                let v=dy>>>scale;
                if(attr&8192) v=size-1-v;
                for(let dx=0;dx<w;dx++) {
                    const col=(x+dx)&511;
                    if(col>=320) continue;
                    let colour=ink;
                    if(!rect) {
                        let u=dx>>>scale;
                        if(attr&4096)u=size-1-u;
                        if(tile>=64) {
                            if(!tiles[16384+(tile-64)*64+v*8+u])continue;
                        } else {
                            const q=tiles[tile*256+v*16+u];
                            if(!q) continue;
                            colour=(ink<<4)|q;
                        }
                    }
                    if(colour) {
                        const address=row*320+col;
                        p[address]=this.pens[colour];this.index[address]=colour;this.object[address]=i>>1;
                    }
                }
            }
        }
        return p;
    }
    paint(target,words,mode) {
        if(this.renderer){this.renderer.render(words,mode,target);return;}
        const p=this.render(words,mode), lut=this.lookup;
        for(let i=0;i<p.length;i++) target[i]=lut[p[i]];
    }
}
globalThis.G16={Computer,Fabric,Display,hex,disasm,signed,SYS,clockWord};
})();
