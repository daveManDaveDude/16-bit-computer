"use strict";
// Each probe receives real cartridge data, sampled at a documented boundary.
// h and v are physical 720p pixel coordinates, including the blank intervals.
G16.Probes=class Probes {
    constructor(cpu,display,art) {
        this.cpu=cpu;this.video=display;this.art=art;
        this.blocks=Object.fromEntries(Object.entries(cpu.fabric.net.parts).map(
            ([key,net])=>[key,new G16.Fabric(net)]));
        this.h=640;this.v=400;this.lane=0;this.address=0;
        this.voiceId=0;this.sampleNumber=127;this.character=5;
        this.register="a";
        this.registers={a:"Accumulator",x:"Index",pc:"Program counter",sp:"Operand pointer",rp:"Return pointer",
                        ir:"Instruction",ticks:"Frame counter",keys:"Keys",aux:"Auxiliary input"};
        this.banks={
            "RAM latches":["ram","priorRam","written","RAM"],
            "Operand latches":["stack","priorStack","stackWritten","Operand"],
            "Return latches":["returns","priorReturns","returnsWritten","Return"]
        };
        this.focus=null;
        this.menu={
            "Register latches":"cells","RAM latches":"cells","Operand latches":"cells","Return latches":"cells",
            "Button filter":"buttons",
            "720p raster":"beam","Sprite fetch":"object","Colour mixer":"mixer","TMDS lane":"link",
            "Effect voice":"voice","HDMI audio packet":"island"
        };
        this.choices={
            cells:["q","q_bar","data","master","master_bar","enable","load","transfer","master_set_n","master_reset_n","q_set_n","q_reset_n"],
            buttons:["keys","external","pins","sync","buttons","next_buttons","stable","next_stable"],
            beam:["sky_address","line_address","row_base","band","h","v","next_h","next_v","active","hsync","vsync","vblank"],
            object:["pattern","pixel","texel","position","attributes","column","row","dx","dy","tile","double","width","height","inside","u","v","write"],
            mixer:["colour","pen","mode","opaque","foreground","backdrop","sky","base","red","green","blue"],
            link:["symbol","byte","control","active","bias","weight","prefix","ones","sent_ones","flip","next_bias"],
            voice:["left","right","level","wave","triangle","age","volume","attack","product","phase","pitch",
                "slide","next_phase","next_pitch","noise","next_noise","pole","next_pole","error","slot"],
            island:["green","red","blue","green_nibble","red_nibble","blue_nibble","header","header_check","status",
                    "sample_check","second_check","left","right","left_1","right_1","paired","index","character","sync"]
        };
    }
    effectData() {
        const id=this.voiceId||(this.cpu.sound>=1&&this.cpu.sound<=8?this.cpu.sound:1);
        if(this.pcm?.id!==id)this.pcm=G16.effectPCM(id,true);
        this.sampleNumber=Math.max(0,Math.min(this.sampleNumber,this.pcm.length-1));
        return this.pcm;
    }
    soundProbe(key) {
        const hw=this.blocks[key],pcm=this.effectData(),t=this.sampleNumber;
        const voice=G16.effectNames[pcm.id-1];
        let before,after;
        let note=voice+" · sample "+t+" · L "+pcm.left[t]+" R "+pcm.right[t];
        if(key==="voice"){
            before=hw.drive(G16.voicePins(pcm,Math.max(0,t-1)));
            after=hw.drive(G16.voicePins(pcm,t));
        } else {
            const n=this.character;
            const prior=t-((t&15)===1?2:1);
            before=hw.drive(G16.packetPins(pcm,n?t:Math.max(0,prior),(n+31)%32));
            after=hw.drive(G16.packetPins(pcm,t,n));
            note+=" · subpacket "+Number((t&15)===1)+" · sync low";
        }
        return {before,events:hw.events(before,after),note};
    }
    storage(old,d,enabled) {
        const hw=this.blocks.cells;
        hw.set("load",0);hw.set("transfer",0);hw.set("enable",0);hw.set("data",old);
        for(const k of ["master","q"]) {
            hw.net.names[k].forEach((pin,i)=>hw.values[pin]=(old>>>i)&1);
            hw.net.names[k+"_bar"].forEach((pin,i)=>hw.values[pin]=1^((old>>>i)&1));
        }
        hw.settle(0,hw.net.gates.length);
        const trace=hw.trace(hw.values.slice(),[
            ["Data",{data:d,enable:+enabled}],["Load",{load:1}],["Hold",{load:0}],
            ["Transfer",{transfer:1}],["Close",{transfer:0}]
        ]);
        hw.values.set(trace.current);
        return trace;
    }
    // Find the uppermost object under the cursor. If sky is visible, inspect
    // the selected display-list entry or slot zero to show the failed bounds test.
    at(h,v,slot) {
        const x=h>>2,y=v>>2;
        const addr=y*320+x;
        const visible=h<1280&&v<720;
        const pen=visible?this.video.index[addr]:0;
        const layer=visible?this.video.object[addr]:-1;
        const entry=slot??(layer>=0?layer:0);
        return {x,y,h,v,addr,pen,layer,entry,visible};
    }
    drive(block,p,bias=0) {
        const hw=this.blocks[block],cpu=this.cpu,art=this.art;
        const {x,y,h,v,addr,pen,entry,visible}=p;
        if(block==="beam")return hw.drive({h,v});
        if(block==="mixer") {
            const backdrop=art.raster[(y>>2)*16+art.sky[addr]]||0;
            return hw.drive({mode:cpu.mode,pen,backdrop,foreground:art.pens[pen]});
        }
        if(block==="object") {
            hw.set("position",cpu.front[2*entry]||0);
            hw.set("attributes",cpu.front[2*entry+1]||0);
            hw.set("column",x);hw.set("row",y);
            hw.settle(0,hw.net.cut);
            hw.set("texel",this.video.tiles[hw.read("pattern")]||0);
            hw.settle(hw.net.cut,hw.net.gates.length);
            return hw.values.slice();
        }
        if(block==="link") {
            const rgb=this.video.lookup[this.video.frame[addr]]||0;
            const ctrl=this.lane===2?(+(h>=1390&&h<1430)|((v>=725&&v<730)<<1)):0;
            return hw.drive({byte:rgb>>>(8*this.lane)&255,active:+visible,control:ctrl,bias});
        }
    }
    sample(name) {
        const block=this.menu[name],hw=this.blocks[block],cpu=this.cpu;
        if(block==="voice"||block==="island")return this.soundProbe(block);
        const read=(name,source=cpu.sample)=>cpu.fabric.read(name,source);
        if(block==="cells") {
            const mem=this.banks[name],a=this.address,key=this.register;
            let old,d,label,enabled=true;
            if(mem) {
                old=cpu[mem[1]][a];d=cpu[mem[0]][a];enabled=cpu[mem[2]][a];
                label=mem[3]+" $"+G16.hex(a)+(enabled?" · last write":" · unwritten");
            } else if(cpu.fabric.net.names["next_"+key]) {
                old=read(key);d=read("next_"+key);
                label=this.registers[key]+" · sampled write";
            } else {
                old=read(key,cpu.previous);d=read(key);
                label=this.registers[key]+" · successive samples";
            }
            const trace=this.storage(old,d,enabled);
            return {...trace,note:label+" · $"+G16.hex(old)+" → $"+G16.hex(d)};
        }
        if(block==="buttons") {
            const drive=k=>{
                const b=k&64?k&3:0;
                return hw.drive({pins:b,sync:b,buttons:b,stable:65535,external:k&64?k&60:k});
            };
            const before=drive(read("keys",cpu.previous)),after=drive(read("keys"));
            return {before,events:hw.events(before,after),note:"Settled controller pins · 27 MHz"};
        }
        if(this.focus!==cpu.front){
            this.video.render(cpu.front,cpu.mode);
            this.focus=cpu.front;
        }
        const p=this.at(this.h,this.v);
        const last=this.at(this.h?this.h-1:1649,this.h?this.v:(this.v+749)%750,p.entry);
        let bias=0;
        // Blanking zeros running disparity. Replay every active byte from
        // the beginning of this physical scan line to recover the exact bias.
        if(block==="link"&&this.v<720&&this.h<=1280) {
            for(let i=0;i<this.h-1;i++) {
                this.drive(block,this.at(i,this.v),bias);
                bias=hw.read("next_bias");
            }
        }
        const before=this.drive(block,last,bias);
        const after=this.drive(block,p,block==="link"?hw.read("next_bias"):0);
        let note=p.visible?"Pixel ("+p.x+", "+p.y+") · "+(p.layer<0?"sky":"object "+p.layer):"Blanking";
        if(block==="object"&&p.layer<0) note+=" · probing slot 0";
        if(block==="object") {
            const inputs=Object.fromEntries(["position","attributes","column","row"].map(k=>[k,hw.read(k,after)]));
            return {...hw.trace(before,[["Address",inputs],["Tile ROM",{texel:hw.read("texel",after)}]]),note};
        }
        return {before,events:hw.events(before,after),note};
    }
};
