"use strict";
// A bounded fan-in view keeps even the 16-bit carry chain readable. Every
// internal gate in the netlist is also addressable by wire number.
class LogicView {
    constructor(cpu, probes, onPause, bitDisplay) {
        this.cpu=cpu;
        this.probes=probes;
        this.hw=cpu.fabric;
        this.net=this.hw.net;
        this.pause=onPause;
        this.displayBits=bitDisplay;
        this.history=[];
        this.index=0;
        this.canvas=document.getElementById("schematic");
        this.ctx=this.canvas.getContext("2d");
        this.zoom=1; this.x=0; this.y=0;
        this.input=id=>document.getElementById(id);
        this.timing=new TimingView(this);
        this.audioScope=new G16.VoiceView(this);
        const reg=this.input("registerName");
        for(const [key,name] of Object.entries(probes.registers))reg.add(new Option(name,key));
        reg.onchange=()=>{probes.register=reg.value;this.last=null;this.update(this.isRunning);};
        this.categories={
            "Arithmetic unit":["sum","sum.carry","difference","difference.carry","negative","immediate_sum","alu"],
            "Accumulator":["a","next_a","x","next_x"],
            "Program counter":["pc","seq","target","next_pc","code_address"],
            "Instruction decoder":["ir","group","op","binary","halt","put","show","sfx","call","store","push","out"],
            "Work RAM":["address","indexed","ram","store"],
            "Operand stack":["sp","next_sp","stack_index","left"],
            "Return stack":["rp","next_rp","return_index","link"],
            "Shifter":["shift_left","shift_right","arithmetic_right"],
            "Comparators":["comparisons","difference"],
            "Cartridge":["rom","code_address","ir"],
            "Controller":["keys","aux","ticks"],
            "Display port":["put","show","a","out"],
            "Audio port":["sfx","a"]
        };
        for(const [name,id] of Object.entries(probes.menu))this.categories[name]=probes.choices[id];
        for(const [id,key] of [["horizontal","h"],["vertical","v"],["lane","lane"],["cellAddress","address"]]) {
            this.input(id).onchange=e=>{
                const el=e.target;
                probes[key]=Math.min(id==="lane"?2:+el.max,Math.max(0,Math.round(+el.value)));
                el.value=probes[key];
                this.last=null;this.update(this.isRunning);
            };
        }
        const comp=this.input("component");
        for(const [id,key] of [["readFrom","from"],["readTo","to"],["readBit","bit"]]){
            this.input(id).onchange=e=>{
                const fields=probes.columns[probes.readers[this.part]];
                fields[key]=Math.max(0,Math.min(+e.target.max,Math.round(+e.target.value)));
                this.choose(this.part,this.signal,this.index);
            };
        }
        for(const name of Object.keys(this.categories))comp.add(new Option(name,name));
        comp.onchange=()=>this.choose(comp.value);
        this.input("signal").onchange=e=>this.pick(e.target.value,0);
        this.input("follow").onclick=()=>this.go(Number(this.input("wire").value));
        this.input("wire").max=this.hw.size-1;
        this.input("wire").onkeydown=e=>{if(e.key==="Enter") this.go(Number(e.target.value));};
        this.input("fit").onclick=()=>this.fit();
        this.input("minus").onclick=()=>this.scale(.8);
        this.input("plus").onclick=()=>this.scale(1.25);
        this.input("prevNode").onclick=()=>{if(this.history.length)this.go(this.history.pop(),false);};
        this.input("delay").oninput=e=>{
            const requested=+e.target.value;
            this.freeze();
            this.seek(Math.min(requested,this.events.length));
        };
        this.input("pulse").onclick=()=>{
            this.freeze();
            this.seek(0); this.replaying=true;
            this.time=performance.now();
        };
        this.input("bits").onclick=e=>{
            const b=e.target.closest("button");
            if(b)this.pick(this.signal,+b.dataset.bit);
        };
        this.input("gateInfo").onclick=e=>{
            const b=e.target.closest("[data-wire]"); if(b)this.go(+b.dataset.wire);
        };
        this.canvas.addEventListener("wheel",e=>{
            e.preventDefault();
            this.scale(e.deltaY>0?.9:1.11,e.offsetX,e.offsetY);
        },{passive:false});
        this.canvas.onpointerdown=e=>{
            this.canvas.setPointerCapture(e.pointerId);
            this.drag={x:e.offsetX,y:e.offsetY,atX:this.x,atY:this.y};
        };
        this.canvas.onpointermove=e=>{
            if(!this.drag){this.canvas.style.cursor=this.hit(e)?"pointer":"grab";return;}
            this.x=this.drag.atX+e.offsetX-this.drag.x;
            this.y=this.drag.atY+e.offsetY-this.drag.y;
            this.draw();
        };
        this.canvas.onpointerup=e=>{
            if(this.drag&&Math.hypot(this.drag.x-e.offsetX,this.drag.y-e.offsetY)<5) {
                const hit=this.hit(e);
                if(hit&&hit.id!==this.selected)this.go(hit.id);
            }
            this.drag=null;
        };
        this.canvas.onpointercancel=()=>{this.drag=null;};
        new ResizeObserver(()=>this.fit()).observe(this.canvas);
        this.choose("Arithmetic unit","sum",7);
    }
    choose(name,signal,bit=0) {
        this.input("component").value=name;
        const block=this.probes.menu[name];
        this.part=name;
        this.hw=this.probes.blocks[block]||this.cpu.fabric;
        this.net=this.hw.net;
        this.input("wire").max=this.hw.size-1;
        this.input("coordinates").hidden=!["beam","object","mixer","link"].includes(block);
        this.input("putOrigin").hidden=this.input("coordinates").hidden;
        this.input("audioScope").hidden=block!=="voice"&&block!=="island";
        this.input("charPin").hidden=block!=="island";
        this.input("horizontal").value=this.probes.h;
        this.input("vertical").value=this.probes.v;
        this.input("channel").hidden=block!=="link";
        const bank=this.probes.banks[name];
        const readKey=this.probes.readers[name],column=this.probes.columns[readKey];
        this.input("columnPins").hidden=!column;
        if(column){
            this.hw.select(column.to);
            for(const [id,key] of [["readFrom","from"],["readTo","to"],["readBit","bit"]]){
                this.input(id).max=(key==="bit"?column.width:column.depth)-1;
                this.input(id).value=column[key];
            }
            this.input("readLatch").hidden=readKey==="rom";
        }
        this.input("registerPin").hidden=name!=="Register latches";
        this.input("ramPin").hidden=!bank;
        if(bank){
            this.input("cellAddress").max=this.cpu[bank[0]].length-1;
            this.probes.address=Math.min(+this.input("cellAddress").max,this.probes.address);
        }
        this.input("cellAddress").value=this.probes.address;
        this.last=null;this.note="";
        this.base=null;this.events=[];this.justChanged=null;
        this.values=this.hw.values;
        const list=this.input("signal");
        list.replaceChildren();
        for(const s of this.categories[name]) list.add(new Option(s.replaceAll("_"," "),s));
        this.pick(signal||this.categories[name][0],bit);
        this.update(this.isRunning);
    }
    pick(signal,bit) {
        this.signal=signal;
        this.index=bit;
        this.input("signal").value=signal;
        this.history=[];
        this.go(this.net.names[signal][bit],false);
    }
    go(id,remember=true) {
        if(!Number.isInteger(id)||id<0||id>=this.hw.size)return;
        if(remember && this.selected!==id)this.history.push(this.selected);
        this.selected=id;
        this.input("wire").value=id;
        this.input("prevNode").disabled=!this.history.length;
        this.nodes=[];this.edges=[];
        this.fit();
        this.renderInfo();
        this.timing.draw();
    }
    fit() {
        const W=this.canvas.clientWidth,H=this.canvas.clientHeight;
        if(!W||!H)return;
        this.nodes=[];this.edges=[];
        // Allocate rows only to real leaves. Tied NAND inputs share one.
        const limit=W<600||H<278?2:3;
        let rows=0,depth=0;
        const expand=(id,d)=>{
            const isGate=id>=this.hw.start;
            const node={id,d,isGate,more:isGate&&d===limit};
            this.nodes.push(node);depth=Math.max(depth,d);
            if(isGate&&d<limit) {
                const [a,b]=this.net.gates[id-this.hw.start];
                const n1=expand(a,d+1),n2=a===b?n1:expand(b,d+1);
                this.edges.push([n1,node,-9],[n2,node,9]);
                node.row=(n1.row+n2.row)/2;
            } else node.row=rows++;
            return node;
        };
        expand(this.selected,0);
        const side=W>=600&&(H-48)/rows<52;
        const left=side?Math.min(198,W*.27):Math.min(94,W*.19);
        const right=Math.min(97,W*.18);
        const dx=Math.min(270,(W-left-right)/Math.max(1,depth));
        const dy=Math.min(107,(H-50)/rows);
        this.zoom=this.fitZoom=Math.min(1.45,dx/143,dy/(side?40:53));
        for(const n of this.nodes) {
            n.x=-n.d*dx/this.zoom;
            n.y=(n.row-(rows-1)/2)*dy/this.zoom;
            n.side=side&&n.d===depth;
            n.maxLabel=(n.side?left-59*this.zoom:Math.min(dx-8,2*right-10))/this.zoom;
        }
        this.x=(W+dx*depth+left-right)/2;
        this.y=H*.5-7;
        this.draw();
    }
    scale(factor,cx=this.canvas.clientWidth/2,cy=this.canvas.clientHeight/2) {
        const prev=this.zoom;
        this.zoom=Math.min(4,Math.max(.2,this.zoom*factor));
        this.x=cx+(this.x-cx)*this.zoom/prev;
        this.y=cy+(this.y-cy)*this.zoom/prev;
        this.draw();
    }
    hit(e) {
        return this.nodes.find(n=>Math.abs((e.offsetX-this.x)/this.zoom-n.x)<45&&Math.abs((e.offsetY-this.y)/this.zoom-n.y)<19);
    }
    freeze() {
        // Pausing normally takes a fresh instruction sample. Keep the graph
        // beneath the pointer still while the rest of the debugger pauses.
        this.replaying=false;
        if(!this.isRunning)return;
        this.pinning=true;
        try {this.pause(true);} finally {this.pinning=false;}
        this.isRunning=false;this.last=this.cpu.captureId;this.frozen=true;
    }
    update(running) {
        if(this.pinning)return;
        if(running&&!this.isRunning)this.last=null;
        this.isRunning=running;
        if(this.last!==this.cpu.captureId) {
            this.replaying=false;this.frozen=false;
            this.last=this.cpu.captureId;
            let trace;
            if(this.hw===this.cpu.fabric) {
                const run=this.cpu.timedTrace;
                trace=run?{...run,before:run.before.slice()}:
                    this.hw.instructionTrace(this.cpu.previous.slice(),this.cpu.sample);
                this.note="PC $"+G16.hex(this.hw.read("pc",this.cpu.sample));
                if(run)this.note+=" · Timed "+(run.events.length-run.phases.length)+" τ";
            } else {
                trace=this.probes.sample(this.part);
                this.note=trace.note;
                if(!this.input("audioScope").hidden)this.audioScope.draw();
            }
            this.base=trace.before;this.events=trace.events;
            this.timing.capture(trace);
            this.input("delay").max=this.events.length;
            this.input("pulse").disabled=!this.events.length;
            this.input("delay").disabled=!this.events.length;
            this.seek(this.events.length);
        }
    }
    animate(now) {
        if(!this.replaying)return;
        const n=Math.floor((now-this.time)/75);
        if(n!==this.tick)this.seek(Math.min(n,this.events.length));
        if(n>=this.events.length)this.replaying=false;
    }
    seek(t) {
        this.tick=t;
        this.values=this.base.slice();
        for(let i=0;i<t;i++) for(const w of this.events[i])this.values[w]^=1;
        this.justChanged=new Set(this.events[t-1]||[]);
        this.input("delay").value=t;
        this.input("delayTxt").textContent=this.events.length?t+" / "+this.events.length:"Steady";
        this.renderInfo();this.draw();this.timing.draw();
    }
    renderInfo() {
        const hw=this.hw, id=this.selected, v=this.values||this.cpu.sample;
        const bit=hw.read(this.signal,v);
        this.input("scopeTitle").textContent=hw.region(id);
        const width=this.net.names[this.signal].length;
        this.input("bits").innerHTML=this.displayBits(bit,width,this.net.names[this.signal].indexOf(id),true);
        const label=hw.names.get(id)|| (id<2?["GND","VCC"][id]:"NAND "+id);
        const link=w=>'<button class="wirelink" data-wire="'+w+'">#'+w+' · '+v[w]+'</button>';
        let s='<div class="opline"><b>'+label+'</b></div><div class="row">Output <b class="'+(v[id]?"on":"")+'">'+v[id]+'</b></div>';
        if(id>=hw.start) {
            const [a,b]=this.net.gates[id-hw.start];
            s+='<div class="row">Input A '+link(a)+'</div><div class="row">Input B '+link(b)+'</div>';
        }
        s+='<div class="row">Fan-out <b>'+hw.loads[id].length+'</b></div>';
        if(hw.loads[id].length)s+='<div class="row">Drives '+hw.loads[id].slice(0,2).map(link).join(" ")+'</div>';
        this.input("gateInfo").innerHTML=s;
        let toggles=0;
        for(const stage of this.events||[]) toggles+=stage.length;
        this.input("probeNote").textContent=(this.isRunning?"Live · ":this.frozen?"Captured · ":"Paused · ")+this.note+" · "+toggles+
            " transitions. Each NAND adds one delay unit (τ). "+this.net.gates.length.toLocaleString("en-US")+" gates in this circuit.";
    }
    draw() {
        const c=this.ctx, cv=this.canvas, v=this.values||this.cpu.sample;
        const ratio=devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;
        if(!W||!H||!this.nodes.length)return;
        if(cv.width!==Math.round(W*ratio)||cv.height!==Math.round(H*ratio)){
            cv.width=Math.round(W*ratio); cv.height=Math.round(H*ratio);
        }
        c.setTransform(ratio,0,0,ratio,0,0);c.clearRect(0,0,W,H);
        c.translate(this.x,this.y);c.scale(this.zoom,this.zoom);
        const colour=w=>this.justChanged?.has(w)?"#ffb176":v[w]?"#5ae0bc":"#576477";
        for(const [from,to,dy] of this.edges) {
            const a=from.x+34,b=to.x-27,m=(a+b)/2+dy;
            c.strokeStyle=colour(from.id);c.lineWidth=1.6;
            c.beginPath();c.moveTo(a,from.y);c.lineTo(m,from.y);c.lineTo(m,to.y+dy);c.lineTo(b,to.y+dy);c.stroke();
        }
        c.textBaseline="middle"; c.textAlign="center";
        for(const n of this.nodes) {
            c.save();c.translate(n.x,n.y);
            c.fillStyle=n.id===this.selected?"#402b20":"#202732";
            c.strokeStyle=n.id===this.selected?"#ffad70":"#8290a6";c.lineWidth=1.4;
            c.beginPath();
            if(n.isGate) {
                c.moveTo(-27,-16);c.lineTo(2,-16);c.arc(2,0,16,-Math.PI/2,Math.PI/2);
                c.lineTo(-27,16);c.closePath();c.fill();c.stroke();
                c.beginPath();c.arc(22,0,4,0,Math.PI*2);c.fill();c.stroke();
            } else {c.roundRect(-35,-15,60,30,5);c.fill();c.stroke();}
            c.beginPath();c.moveTo(26,0);c.lineTo(44,0);c.strokeStyle=colour(n.id);c.stroke();
            c.fillStyle=colour(n.id);c.beginPath();c.arc(39,0,3.4,0,Math.PI*2);c.fill();
            c.font="bold 15px Consolas, monospace";c.fillText(String(v[n.id]),-5,1);
            c.font=Math.max(11,12/this.fitZoom)+"px Consolas, monospace";c.fillStyle="#bec8d8";
            const label=this.hw.names.get(n.id)||(n.id<2?["GND","VCC"][n.id]:"N"+n.id);
            if(n.more){c.fillStyle="#8897aa";c.fillText("···",-42,0);c.fillStyle="#bec8d8";}
            if(n.side)c.textAlign="right";
            c.fillText(label,n.side?-55:-4,n.side?0:-27,n.maxLabel);
            c.restore();
        }
        this.input("zoomLabel").textContent=Math.round(100*this.zoom)+"%";
    }
}
