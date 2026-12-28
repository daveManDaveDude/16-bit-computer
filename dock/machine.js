"use strict";
// One G16 runs both ROMs. D16's reference raster addresses a contiguous
// logical space. Exchange the two protected ranges on entry and undo the
// exchange on exit to implement the FPGA's SDRAM translations in place.
(()=>{
const yieldToGame=Symbol("Cartridge selected");
function mapPages(words){
    const memory=new Uint32Array(words.buffer);
    function exchange(a,b,count){
        for(let i=0;i<count;i++){
            const x=memory[a+i];
            memory[a+i]=memory[b+i];
            memory[b+i]=x;
        }
    }
    exchange(0,0x180000,0x40000);
    exchange(0x140000,0x1d0000,0x10000);
}
G16.Resident=class Resident extends G16.Beacon {
    enter(mode){
        if(mode===1||mode===2)this.cached=false;
        if(this.cartridge){
            mapPages(this.ram);
            this.cpu.onSound=this.beaconSound;
            this.cartridge=null;
            this.gameVisible=false;
        }
        super.enter(mode);
    }
    editorValue(name){
        if(!this.cartridge)return super.editorValue(name);
        // Keep the unsaved-work guard live while Beacon is suspended.
        return this.ram[0x304000+this.data.symbols[name][0]];
    }
    send(v,previous){
        if(this.mode===0&&!this.ext&&v===0x2004)throw yieldToGame;
        if(this.ext===2&&this.index>=0x80000)this.cached=false;
        super.send(v,previous);
    }
    launch(){
        const {rom,image}=this.data.slot,c=this.cpu;
        if(!this.mounted||image.length!==0x600000)throw Error("Invalid D16 volume");
        this.ram.set(c.ram,0x4000);
        this.lastOut=this.outValid=this.stopped=this.guestChar=this.guestAux=0;
        this.beaconSound=c.onSound;
        mapPages(this.ram);
        if(!this.cached){
            new Uint8Array(this.ram.buffer).set(image);
            this.loads=(this.loads||0)+1;
            this.cached=true;
        }else this.ram.fill(0,0xa0000,0xc0000);
        c.rom.set(this.ram.subarray(0x2fc000,0x300000));
        c.reset(this.engine==="timed");
        this.cartridge=new D16Game(rom,null,null,this,true);
        this.mode=4;
        this.nextInput=[];
        this.resetBus();
    }
    advance(budget=150000){
        if(!this.cartridge){
            try{return super.advance(budget);}
            catch(e){
                if(e!==yieldToGame)throw e;
                this.launch();
                return false;
            }
        }
        const g=this.cartridge;
        if(!g.inFrame){
            g.begin(...this.nextInput);
            this.nextInput=[];
        }
        for(let i=0;i<budget;i++){
            this.total++;
            if(g.step(this.engine!=="isa",this.engine==="timed")){
                g.gpu.picture();
                this.gameVisible=true;
                return true;
            }
            if(this.cpu.halted){
                this.enter(0);
                return false;
            }
        }
        return false;
    }
};
})();
