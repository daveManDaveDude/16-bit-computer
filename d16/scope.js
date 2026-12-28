// Inspect the G16 at SHOW or on the last NAND instruction in a time slice.
// A single timed step also exposes each intervening change to the pins.
"use strict";
globalThis.D16Scope=class {
    constructor($){
        this.$=$;
        const field=$("gates"),delay=$("delay");
        this.canvas=field;
        this.ctx=field.getContext("2d",{alpha:false});
        this.cols=225;
        this.selected=0;
        this.cell=5;
        this.shades=["#484b52","#b7d6c0","#ff6844"];
        field.addEventListener("pointermove",e=>{
            const r=field.getBoundingClientRect();
            const x=Math.floor((e.clientX-r.left)*this.cols/r.width);
            const y=Math.floor((e.clientY-r.top)*this.rows/r.height);
            const i=x+y*this.cols;
            if(i>=this.size||i<0||i===this.selected)return;
            this.selected=i;
            this.draw();
        });
        delay.oninput=()=>this.draw();
    }
    update(c,stopped){
        const f=c.fabric,$=this.$,trace=stopped?c.timedTrace:null;
        if(this.f===f&&this.id===c.captureId&&trace===this.trace)return;
        this.f=f;this.trace=trace;this.id=c.captureId;
        if(!this.size){
            this.size=f.net.gates.length;
            this.rows=Math.ceil(this.size/this.cols);
            this.canvas.width=this.cell*this.cols;
            this.canvas.height=this.cell*this.rows;
            $("gatecount").textContent=this.size.toLocaleString()+" NAND gates";
        }
        this.previous=c.previous;
        this.sample=c.sample;
        const d=$("delay");
        d.hidden=!trace;
        if(trace){
            d.max=trace.events.length;
            d.value=d.max;
        }
        this.draw();
    }
    draw(){
        const {f,$,trace,sample,previous,ctx,cell,cols,shades,selected}=this;
        const state=trace?trace.before.slice():sample;
        const changed=trace?new Uint8Array(state.length):null;
        const last=trace?Number($("delay").value):0;
        if(trace){
            for(let i=0;i<last;i++)for(const w of trace.events[i]){
                state[w]^=1;
                if(i+1===last)changed[w]=1;
            }
        }
        const suffix=p=>f.names.get(p)||(p<2?String(p):p<f.start?"Pin "+p:"G"+(p-f.start));
        const wire=f.start+selected,[a,b]=f.net.gates[selected];
        $("pin").textContent=f.region(wire)+"   /   G"+selected+"    NAND( "+suffix(a)+" = "+state[a]+", "+suffix(b)+" = "+state[b]+" ) → "+state[wire];
        let count=0;
        ctx.fillStyle="#121315";
        ctx.fillRect(0,0,this.canvas.width,this.canvas.height);
        for(let i=0;i<this.size;i++){
            const w=f.start+i,x=(i%cols)*cell,y=Math.floor(i/cols)*cell;
            const diff=changed?changed[w]:previous[w]!==sample[w];
            if(diff)count++;
            ctx.fillStyle=shades[diff?2:state[w]];
            ctx.fillRect(x,y,cell-1,cell-1);
        }
        ctx.strokeStyle="#ffd07a";ctx.lineWidth=2;
        ctx.strokeRect(selected%cols*cell-2,Math.floor(selected/cols)*cell-2,cell+3,cell+3);
        const stage=trace&&trace.phases.filter(p=>p.at<=last).pop();
        const at=f.read("ir",sample)===2?"At SHOW":"At PC $"+G16.hex(f.read("pc",sample));
        $("timing").textContent=trace?
            (stage?stage.label:"Before")+"    Δ "+last+"/"+trace.events.length+"    "+count+" changed":
            at+"    ·    "+count+" gates changed since the previous sample. Step one instruction to trace delays.";
    }
};
