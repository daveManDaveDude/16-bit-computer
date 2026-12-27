/* The workbench keeps frame checkpoints and reconstructs the exact
   instruction between them using the recorded input pins. */
"use strict";
(() => {
const scalars=["pc","a","x","sp","rp","keys","ticks","aux","mode","output","sound","steps",
               "lastSteps","start","halted","lastWrite"];
const banks=["ram","stack","returns","stats","priorRam","priorStack","priorReturns",
             "written","stackWritten","returnsWritten","storeAt"];

// The debugger tracks a write even when the stored value hasn't changed.
// It doesn't add a trace buffer to the virtual machine that runs Forge.
G16.RecordedComputer=class RecordedComputer extends G16.Computer {
    reset(timed=false) {
        super.reset(timed);
        this.storeAt??=new Float64Array(this.ram.length);
        this.storeAt.fill(-1);
    }
    write(address,value) {
        super.write(address,value);
        this.storeAt[address]=this.steps-1;
    }
};

G16.Rewind=class Rewind {
    constructor(cpu,capacity=601) {
        this.cpu=cpu;
        this.capacity=capacity;
        this.clear();
    }
    clear() {
        this.rows=[];
        this.opened=false;
        this.mark();
    }
    mark() {
        const c=this.cpu,r=this.rows;
        if(c.start!==c.steps||c.back.length)throw Error("Expected a frame boundary");
        if(r.length)r.at(-1).input=c.keys;
        const s=r.length===this.capacity?r.shift():{};
        for(const k of scalars)s[k]=c[k];
        for(const k of banks) {
            if(!s[k])s[k]=new c[k].constructor(c[k].length);
            s[k].set(c[k]);
        }
        // A published list is immutable. A future SHOW gets a new array.
        s.front=c.front;
        const prior=c.steps===0?c.previous:c.tailStep===c.steps-1?c.tail:c.sample;
        (s.before??=new Uint8Array(prior.length)).set(prior);
        s.input=c.keys;
        r.push(s);
        this.index=r.length-1;
    }
    get earliest(){return this.rows[0].steps;}
    get current(){return this.rows[this.index];}
    get offset(){return this.cpu.steps-this.current.steps;}
    get lastOffset(){
        const next=this.rows[this.index+1];
        return (next?next.steps-1:this.tip)-this.current.steps;
    }
    open() {
        if(this.opened)return;
        this.opened=true;
        this.tip=this.cpu.steps;
        this.index=this.rows.length-1;
        this.current.input=this.cpu.keys;
    }
    // Resuming an earlier execution branches the timeline at that point.
    commit() {
        if(!this.opened)return false;
        const changed=this.tip!==this.cpu.steps;
        this.rows.length=this.index+1;
        this.opened=false;
        return changed;
    }
    load(c,s) {
        for(const k of scalars)c[k]=s[k];
        for(const k of banks)if(c[k])c[k].set(s[k]);
        c.front=s.front;
        c.back=[];
        c.tailStep=-2;
    }
    seek(step,timed=false) {
        if(!this.opened||!Number.isSafeInteger(step)||step<this.earliest||step>this.tip)
            throw RangeError("Outside retained history");
        let index=this.rows.length-1;
        while(this.rows[index].steps>step)index--;
        this.index=index;
        const c=this.cpu,s=this.current,play=c.onSound;
        this.load(c,s);
        let before=s.before;
        if(step>s.steps) {
            c.keys=s.input;
            c.onSound=null;
            try {
                while(c.steps<step){
                    if(c.halted||c.ticks!==s.ticks)throw Error("History diverged from the recording");
                    if(c.steps===step-1)c.saveTail();
                    c.step();
                }
                before=c.tail;
            } finally {
                c.onSound=play;
            }
        }
        // Capture the requested instruction and its actual predecessor.
        // The intermediate replay is silent and doesn't trip breakpoints.
        c.sample.set(before);
        c.capture(false,timed);
    }
    origin(slot,second=false) {
        // PUT appends a word to the back list. The visible object was
        // submitted in the preceding frame, before the latest SHOW.
        if(!this.index||slot<0||slot*2+1>=this.current.front.length)return -1;
        const s=this.rows[this.index-1];
        const c=this.reader??=new G16.Computer({rom:this.cpu.rom},this.cpu.fabric.net);
        c.rom.set(this.cpu.rom);
        this.load(c,s);
        c.keys=s.input;
        const word=slot*2+Number(second);
        while(c.steps<this.current.steps&&!c.halted) {
            if(c.rom[c.pc]===14&&c.back.length===word) {
                if(c.a!==this.current.front[word])throw Error("Display list changed during replay");
                return c.steps;
            }
            c.step();
        }
        return -1;
    }
};
})();
