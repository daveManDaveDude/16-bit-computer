"use strict";
// The timing view and diagram share one frozen trace. Nonempty phases
// start with pin changes at local time zero, followed by unit NAND delays.
class TimingView {
    constructor(view) {
        this.view=view;
        const el=view.input;
        this.canvas=el("waves");
        this.ctx=this.canvas.getContext("2d");
        const toggle=el("toggleWaves");
        toggle.onclick=()=>{
            this.canvas.hidden=!this.canvas.hidden;
            toggle.setAttribute("aria-pressed",String(!this.canvas.hidden));
            this.draw();
        };
        el("findPulse").onclick=()=>{
            if(!this.pulses?.length)return;
            view.freeze();
            if(this.canvas.hidden)toggle.click();
            const p=this.pulses[this.next++%this.pulses.length];
            view.go(p.wire);
            view.seek(p.start);
        };
        this.canvas.onpointerdown=e=>{
            if(e.offsetX<this.left) {
                const row=this.rows[Math.floor((e.offsetY-this.top)/this.pitch)];
                if(row&&row.id!==view.selected)view.go(row.id);
                return;
            }
            this.canvas.setPointerCapture(e.pointerId);
            view.freeze();
            this.scrub(e);
        };
        this.canvas.onpointermove=e=>{
            if(this.canvas.hasPointerCapture(e.pointerId))this.scrub(e);
            else this.canvas.style.cursor=e.offsetX<this.left?"pointer":"crosshair";
        };
        new ResizeObserver(()=>this.draw()).observe(this.canvas);
    }
    scrub(e) {
        const tick=Math.round((e.offsetX-this.left)/this.step);
        this.view.seek(Math.max(0,Math.min(this.view.events.length,tick)));
    }
    capture(trace) {
        this.phases=trace.phases?.length?trace.phases:[{label:"Signal",at:1}];
        this.pulses=this.view.hw.pulses(trace);this.next=0;
        const b=this.view.input("findPulse");
        b.disabled=!this.pulses.length;
        b.title=this.pulses.length?"Visit "+this.pulses.length+" pulses, widest first":"No repeated transitions within this phase";
    }
    draw() {
        const view=this.view,cv=this.canvas,c=this.ctx;
        const W=cv.clientWidth,H=cv.clientHeight;
        if(!W||!H||!view.base||!this.phases)return;
        const ratio=devicePixelRatio||1;
        if(cv.width!==Math.round(W*ratio)||cv.height!==Math.round(H*ratio)){
            cv.width=Math.round(W*ratio);cv.height=Math.round(H*ratio);
        }
        c.setTransform(ratio,0,0,ratio,0,0);
        c.clearRect(0,0,W,H);
        c.font="12px Consolas, monospace";c.textBaseline="middle";
        const {base,values,events,tick,selected,hw}=view;
        const parents=hw.net.gates[selected-hw.start]||[];
        this.rows=parents.map((id,i)=>({id,text:i?"B":"A",colour:i?"#9cbff6":"#67dfbd"}));
        this.rows.push({id:selected,text:"Q",colour:"#ffb176"});
        const left=this.left=W<520?94:156, right=W-15, top=this.top=27;
        const pitch=this.pitch=(H-top-6)/this.rows.length;
        const length=events.length;
        this.step=(right-left)/(length+1);
        const at=t=>left+t*this.step;
        let current=this.phases[0];
        for(const phase of this.phases)if(phase.at<=tick)current=phase;
        const line=(x,y,u,v,col,width=1)=>{
            c.strokeStyle=col;c.lineWidth=width;
            c.beginPath();c.moveTo(x,y);c.lineTo(u,v);c.stroke();
        };
        for(let k=0;k<this.phases.length;k++) {
            const phase=this.phases[k],x=at(phase.at),end=at(this.phases[k+1]?.at??length+1);
            if(current===phase&&tick){
                c.fillStyle="#23323866";c.fillRect(x,0,end-x,H);
            }
            if(!length)continue;
            line(x,19,x,H,"#465263");
            c.fillStyle=current===phase?"#e4ebf5":"#8997aa";
            const label=c.measureText(phase.label).width+12<end-x?phase.label:phase.label[0];
            if(end-x>=17)c.fillText(label,x+6,14);
        }
        c.fillStyle="#a8b4c5";
        const status=!length?"Steady":!tick?"Before":current.label+" +"+(tick-current.at)+"τ";
        c.fillText(status,12,14,left-17);
        const gap=Math.max(1,Math.ceil(18/this.step));
        for(let i=0;i<=length;i+=gap)line(at(i),top,at(i),H-5,"#2b333d");
        const desc=[status];
        this.rows.forEach(({id,text,colour},r)=>{
            const mid=top+pitch*(r+.5),amp=Math.min(9,pitch*.29);
            const level=q=>mid+(q?-amp:amp);
            line(left,mid,right,mid,"#242b34");
            c.fillStyle=colour;c.fillText(text,12,mid);
            const name=hw.names.get(id)||"#"+id;
            c.fillStyle="#c8d0dd";
            c.fillText(c.measureText(name).width<left-55?name:"#"+id,30,mid);
            c.fillStyle=colour;c.fillText(String(values[id]),left-18,mid);
            let q=base[id];
            c.strokeStyle=colour;c.lineWidth=1.7;
            c.beginPath();c.moveTo(left,level(q));
            for(let t=1;t<=length;t++)if(events[t-1].includes(id)) {
                c.lineTo(at(t),level(q));q^=1;c.lineTo(at(t),level(q));
            }
            c.lineTo(right,level(q));c.stroke();
            c.fillStyle="#14181e";c.beginPath();
            c.arc(at(tick),level(values[id]),3,0,2*Math.PI);c.fill();c.stroke();
            desc.push(text+" "+name+" is "+values[id]);
        });
        line(at(tick),20,at(tick),H-4,"#f5f8fb99");
        cv.setAttribute("aria-label",desc.join(", "));
    }
}
