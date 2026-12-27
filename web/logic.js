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
            if(this.isRunning) {this.pause(true); this.update(false);}
            this.replaying=false;
            this.seek(Math.min(requested,this.events.length));
        };
        this.input("pulse").onclick=()=>{
            if(this.isRunning) this.pause(true);
            this.update(false); this.seek(0); this.replaying=true;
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
        this.input("horizontal").value=this.probes.h;
        this.input("vertical").value=this.probes.v;
        this.input("channel").hidden=block!=="link";
        this.input("ramPin").hidden=name!=="RAM latches";
        this.input("cellAddress").value=this.probes.address;
        this.last=null;this.note="";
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
        // Expand both dependencies. Tied inputs share one parent symbol.
        const expand=(id,depth,y,span)=>{
            const isGate=id>=this.hw.start;
            const node={id,x:590-depth*181,y,isGate,more:isGate&&depth===3};
            this.nodes.push(node);
            if(isGate&&depth<3) {
                const [a,b]=this.net.gates[id-this.hw.start];
                const n1=expand(a,depth+1,a===b?y:y-span/4,span/2);
                const n2=a===b?n1:expand(b,depth+1,y+span/4,span/2);
                this.edges.push([n1,node,-9],[n2,node,9]);
            }
            return node;
        };
        expand(id,0,0,508);
        this.fit();
        this.renderInfo();
    }
    fit() {
        if(!this.canvas.clientWidth)return;
        const xmin=Math.min(...this.nodes.map(n=>n.x))-65;
        const xmax=670;
        const ymax=Math.max(...this.nodes.map(n=>Math.abs(n.y)))+62;
        this.zoom=Math.min(1.55,(this.canvas.clientWidth-22)/(xmax-xmin),(this.canvas.clientHeight-30)/(2*ymax));
        this.x=(this.canvas.clientWidth-(xmax+xmin)*this.zoom)/2;
        this.y=this.canvas.clientHeight*.5-6;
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
        return this.nodes.find(n=>Math.abs((e.offsetX-this.x)/this.zoom-n.x)<49&&Math.abs((e.offsetY-this.y)/this.zoom-n.y)<30);
    }
    update(running) {
        this.isRunning=running;
        if(this.last!==this.cpu.captureId) {
            this.replaying=false;
            this.last=this.cpu.captureId;
            if(this.hw===this.cpu.fabric) {
                this.base=this.cpu.previous.slice();
                this.events=this.hw.events(this.base,this.cpu.sample);
                this.note="PC $"+G16.hex(this.hw.read("pc",this.cpu.sample));
            } else {
                const p=this.probes.sample(this.part);
                this.base=p.before;this.events=p.events;this.note=p.note;
            }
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
        this.input("delayTxt").textContent=this.events.length?t+" / "+this.events.length+" τ":"Steady";
        this.renderInfo();this.draw();
    }
    renderInfo() {
        const hw=this.hw, id=this.selected, v=this.values||this.cpu.sample;
        const bit=hw.read(this.signal,v);
        this.input("scopeTitle").textContent=hw.region(id);
        const width=this.net.names[this.signal].length;
        this.input("bits").innerHTML=this.displayBits(bit,width,this.index,true);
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
        this.input("probeNote").textContent=(this.isRunning?"Live · ":"Paused · ")+this.note+" · "+toggles+
            " transitions. Each NAND adds one delay unit (τ). "+this.net.gates.length.toLocaleString("en-US")+" gates in this circuit.";
    }
    draw() {
        const c=this.ctx, cv=this.canvas, v=this.values||this.cpu.sample;
        const ratio=devicePixelRatio||1,W=cv.clientWidth,H=cv.clientHeight;
        if(!W||!H)return;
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
            c.font="12px Consolas, monospace";c.fillStyle="#bec8d8";
            const label=this.hw.names.get(n.id)||("N"+n.id);
            c.fillText(label,-4,-26);
            if(n.more){c.fillStyle="#8897aa";c.fillText("···",-40,0);}
            c.restore();
        }
        this.input("zoomLabel").textContent=Math.round(100*this.zoom)+"%";
    }
}
