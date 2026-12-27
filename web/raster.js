/* Vesper, accelerated by evaluating 32 independent NAND circuits in each
   JS bitwise operation. Every bit of a wire is a separate screen column.
   The pattern, landscape and palette ROMs are immutable lookups. */
"use strict";
(() => {
class Lanes {
    constructor(block) {
        this.pins=block.net.inputs;
        this.bus=block.net.names;
        this.cut=block.net.cut;
        this.offset=block.start;
        this.gates=block.parents;
        this.value=new Uint32Array(block.size);
        this.value[1]=0xffffffff;
    }
    run(from=0,to=this.gates.length>>1) {
        const v=this.value,p=this.gates;
        for(let i=from*2,w=this.offset+from;i<to*2;i+=2,w++)v[w]=~(v[p[i]] & v[p[i+1]]);
    }
    uniform(bus,n) {
        const v=this.value;
        for(let bit=0;bit<bus.length;bit++)v[bus[bit]]=-((n>>>bit)&1);
    }
    // Scatter one lane into an input bus that was cleared for the group.
    put(bus,lane,n) {
        const v=this.value,mask=1<<lane;
        for(let b=0;n&&b<bus.length;b++,n>>>=1)if(n&1)v[bus[b]]|=mask;
    }
    read(bus,lane=0) {
        const v=this.value;
        let n=0;
        for(let b=bus.length-1;b>=0;b--)n=n*2+((v[bus[b]]>>>lane)&1);
        return n;
    }
}

G16.NandRaster=class NandRaster {
    constructor(display,art,blocks) {
        this.display=display;
        this.obj=new Lanes(blocks.object);
        this.mixer=new Lanes(blocks.mixer);
        // The background ROM never changes. Fetch and pack its lookup
        // results once, using the raster address and palette-band gates.
        const beam=new Lanes(blocks.beam),mix=this.mixer;
        this.background=new Uint32Array(display.frame.length/32*16);
        for(let base=0;base<display.frame.length;base+=32){
            beam.uniform(beam.pins.v,Math.floor(base/320)*4);
            beam.uniform(beam.pins.h,0);
            for(let i=0;i<32;i++)beam.put(beam.pins.h,i,(base%320+i)*4);
            beam.run();
            mix.uniform(mix.pins.backdrop,0);
            for(let i=0;i<32;i++){
                const address=beam.read(beam.bus.sky_address,i);
                const band=beam.read(beam.bus.band,i);
                mix.put(mix.pins.backdrop,i,art.raster[(band<<4)|art.sky[address]]);
            }
            for(let i=0;i<16;i++)this.background[base/2+i]=mix.value[mix.pins.backdrop[i]];
        }
    }
    draw(position,attributes,slot) {
        const obj=this.obj,{pins,bus}=obj,{tiles,index,object}=this.display;
        obj.uniform(pins.position,position);
        obj.uniform(pins.attributes,attributes);
        obj.run(0,obj.cut);
        const width=obj.read(bus.width),height=obj.read(bus.height);
        // Restrict work to candidate rows and groups. The gate-generated
        // write mask decides actual coverage, clipping and transparency.
        for(let dx=0;dx<width;dx+=32) {
            const left=(position+dx)&511;
            obj.uniform(pins.column,0);
            for(let i=0;i<32;i++)obj.put(pins.column,i,(left+i)&511);
            for(let dy=0;dy<height;dy++) {
                const y=(attributes+dy)&255;
                if(y>=180)continue;
                obj.uniform(pins.row,y);
                obj.run(0,obj.cut);
                obj.uniform(pins.texel,0);
                let fetch=obj.value[bus.inside[0]];
                while(fetch){
                    const i=31-Math.clz32(fetch);
                    obj.put(pins.texel,i,tiles[obj.read(bus.pattern,i)]);
                    fetch^=1<<i;
                }
                obj.run(obj.cut);
                let write=obj.value[bus.write[0]];
                while(write) {
                    const i=31-Math.clz32(write);
                    const addr=y*320+((left+i)&511);
                    index[addr]=obj.read(bus.pixel,i);
                    object[addr]=slot;
                    write^=1<<i;
                }
            }
        }
    }
    render(words,mode,target) {
        const {frame,index,object,pens}=this.display;
        index.fill(0);object.fill(-1);
        for(let i=0;i+1<words.length;i+=2)this.draw(words[i],words[i+1],i>>1);
        const mix=this.mixer,{pins,bus}=mix;
        mix.uniform(pins.mode,mode);
        for(let base=0;base<frame.length;base+=32) {
            for(let bit=0;bit<16;bit++)mix.value[pins.backdrop[bit]]=this.background[base/2+bit];
            mix.uniform(pins.pen,0);
            mix.uniform(pins.foreground,0);
            for(let i=0;i<32;i++) {
                const pen=index[base+i];
                mix.put(pins.pen,i,pen);
                mix.put(pins.foreground,i,pens[pen]);
            }
            mix.run();
            for(let i=0;i<32;i++) {
                frame[base+i]=mix.read(bus.colour,i);
                if(target)target[base+i]=0xff000000 | mix.read(bus.blue,i)<<16 |
                                           mix.read(bus.green,i)<<8 | mix.read(bus.red,i);
            }
        }
        return frame;
    }
};
})();
