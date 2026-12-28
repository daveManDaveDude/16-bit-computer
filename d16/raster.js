/* The reference device for the G16 cartridge. Only consumes display lists,
 * the projected segments, and media in the computer's own 8 MiB SDRAM. */
"use strict";
(() => {
const sx = n => n<<16>>16;
const sy = n => n<<17>>17;
const clamp = (n,lo,hi) => n<lo?lo:n>hi?hi:n;
const texBase=0x200000, flatBase=0x180000;
const sky=Int16Array.from({length:320},(_,i)=>Math.round(Math.atan((i-159.5)/160)*1024/(Math.PI*2)));
const rec=Int32Array.from({length:148},(_,i)=>Math.round(81920/Math.abs(147-2*i)));
class Raster {
    constructor(bytes,fine=false){
        this.fine=fine;
        this.order=new Uint32Array(64);
        this.bytes=bytes;
        this.mem=new Uint16Array(bytes.buffer,bytes.byteOffset,bytes.length>>1);
        this.r=new Int32Array(32);
        this.pixels=new Uint8Array(320*180);
        this.geometry=new Int32Array(2048*4);
        this.visible=new Uint16Array(2048);
        this.opaque=new Uint8Array(2048);
        this.ids=new Uint16Array(64);
        this.depth=new Uint16Array(64);
        this.u=new Uint16Array(64);
        this.occupied=new Uint8Array(180);
        this.palette=new Uint32Array(256);
        this.rgb=new Uint32Array(320*180);
        this.resetStats();
    }
    resetStats(){
        this.scanned=this.divisions=this.visits=this.words=this.world=this.overlay=this.traces=0;
        this.maxHits=this.maxDepth=0;
    }
    load(sprites=false){
        const r=this.r, mem=this.mem, v=this.geometry;
        const start=sprites?r[1]:0, n=sprites?r[2]:r[1];
        const block=sprites?0xa0000:r[0]*65536+256;
        if(n<0||n+start>2048||r[0]<1||r[0]>9)throw Error("bad segment buffer");
        for(let i=0; i<n; i++){
            const p=block+i*16,k=(start+i)*4;
            v[k]=sy(mem[p]); v[k+1]=sy(mem[p+1]);
            v[k+2]=sy(mem[p+2]); v[k+3]=sy(mem[p+3]);
            this.opaque[start+i]=sprites?0:mem[p]>>>15;
        }
    }
    cull(){
        const r=this.r, v=this.geometry, c=r[7], s=r[8], total=r[1]+r[2];
        this.count=0;
        for(let i=0; i<total; i++){
            const k=4*i, ax=v[k]-r[4],ay=v[k+1]-r[5],bx=v[k+2]-r[4],by=v[k+3]-r[5];
            const fa=ax*c+ay*s, fb=bx*c+by*s, ha=ax*s-ay*c, hb=bx*s-by*c;
            // Slightly widen each boundary for the rounded ray increments.
            if((fa+ha < -65536 && fb+hb < -65536)||(fa-ha < -65536 && fb-hb < -65536))continue;
            this.visible[this.count++]=i;
        }
    }
    ray(x,y,rx,ry,query){
        const v=this.geometry, depth=this.depth,u=this.u,ids=this.ids,order=this.order;
        const n=query?this.r[1]:this.count;
        this.scanned+=n;
        let used=0,limit=32767;
        if(query)this.traces++;
        for(let j=0;j<n;j++){
            const id=query?j:this.visible[j],k=id*4;
            const ax=v[k]-x, ay=v[k+1]-y, bx=v[k+2]-x, by=v[k+3]-y;
            const a=ax*ry-ay*rx,b=bx*ry-by*rx;
            if((a<0)===(b<0))continue;
            const num=ax*by-ay*bx;
            if(!num || (num<0)!==(a<0))continue;
            const d=Math.abs(a-b);
            if(query && Math.abs(num)>d)continue;
            this.divisions++;
            // The resident painter keeps sixteen more bits just for
            // ordering. Projected heights and G16 queries keep the
            // original integer distance and texture coordinate.
            const distance=Math.abs(num)*8192/d;
            const t=Math.floor(distance);
            const key=this.fine&&!query?Math.floor(distance*65536):t;
            if(t>limit)continue;
            let k2=Math.min(used,63);
            if(used>=64 && key>=order[63])continue;
            while(k2 && order[k2-1]>key){
                order[k2]=order[k2-1];
                ids[k2]=ids[k2-1];u[k2]=u[k2-1];depth[k2]=depth[k2-1];k2--;
            }
            ids[k2]=id|(num>0?0x8000:0);
            depth[k2]=t;
            order[k2]=key;
            u[k2]=Math.min(16383,Math.floor(Math.abs(a)*16384/d));
            used=Math.min(64,used+1);
            if(!query && this.opaque[id])limit=t;
        }
        this.maxHits=Math.max(this.maxHits,used);
        return this.hits=used;
    }
    trace(){
        const r=this.r;
        return this.ray(r[16],r[17],r[18],r[19],true);
    }
    picture(){
        const r=this.r, m=this.mem, art=this.bytes, pixels=this.pixels, used=this.occupied;
        const px=r[4], py=r[5], eye=r[6], lines=r[1];
        const ix=r[8]*13107>>13, iy=-(r[7]*13107>>13);
        let gx=(r[7]<<8)-160*ix+(ix>>1),gy=(r[8]<<8)-160*iy+(iy>>1);
        this.load(true);
        this.cull();
        if(r[3]<0||r[3]>96)throw Error("bad overlay count");
        pixels.fill(0);
        for(let x=0;x<320;x++,gx+=ix,gy+=iy){
            used.fill(0);
            let filled=0;
            // Transparent areas do not claim a pixel. Draw the closest first.
            for(let j=0;j<r[3];j++){
                const base=0xa3000+8*j;
                const u=x-sx(m[base]),sy=sx(m[base+1]),w=m[base+2],h=m[base+3];
                if(u<0||u>=w)continue;
                let ptr=(m[base+4]|m[base+5]<<16)+u*h-sy;
                const hi=Math.min(sy+h,180);
                for(let y=Math.max(0,sy);y<hi;y++){
                    if(used[y])continue;
                    this.overlay++;
                    const pen=art[ptr+y];
                    if(pen===255)continue;
                    pixels[320*y+x]=pen;
                    used[y]=1;
                    if(y<148)filled++;
                }
            }
            const rx=gx>>8,ry=gy>>8;
            const n=this.ray(px,py,rx,ry,false);
            for(let i=0;i<n && filled<148;i++){
                const hit=this.ids[i],id=hit&2047,back=hit>>>15,dist=this.depth[i],frac=this.u[i];
                this.maxDepth=Math.max(i+1,this.maxDepth);
                let step=dist*26214>>7,z=eye*65536+step*73+(step>>1);
                if(id>=lines){
                    const base=0xa0000+16*(id-lines),width=m[base+4],top=sx(m[base+5]);
                    const height=m[base+8],style=m[base+9];
                    const col=width*frac>>14;
                    const ptr=(m[base+6]|m[base+7]<<16)+height*(style&256?width-col-1:col);
                    const shade=style&512?0:clamp((style&15)+(dist>>8)-(r[11]&7),0,15);
                    for(let y=0;y<148;y++,z-=step){
                        this.visits++;
                        if(used[y])continue;
                        const v=top-1-(z>>16);
                        if(v<0||v>=height)continue;
                        this.world++;
                        const c=art[ptr+v];
                        if(c===255 || (style&1024 && (y^x^r[12])&1))continue;
                        pixels[y*320+x]=art[0x2000+(shade<<8)+c];
                        used[y]=1;filled++;
                    }
                    continue;
                }
                const line=(r[0]<<16)+256+(id<<4),sides=m[line+5];
                const front=back?sides>>8:sides&255,other=back?sides&255:sides>>8;
                if(front===255)continue;
                const a=0xa4000+4*front,b=0xa4000+4*other;
                const f1=sx(m[a]),c1=sx(m[a+1]),floor=m[a+2]&255,ceil=m[a+2]>>8;
                const f2=sx(m[b]),c2=sx(m[b+1]),skyJoin=!ceil && !(m[b+2]>>8);
                const side=line+6+4*back,ofs=sx(m[side+1]),flags=m[side+3]>>8;
                const mid=m[side+2]&255,upper=m[side+2]>>8,lower=m[side+3]&255;
                const u=sx(m[side])+(m[line+4]*(back?16384-frac:frac)>>14)+(flags&4?r[12]:0);
                const light=(m[a+3]&15)-(r[11]&7);
                const shade=clamp(light+(dist>>8),0,15);
                const du=0x800+2*upper,dl=0x800+2*lower,dm=0x800+2*mid;
                const top=ofs+(flags&1?c1:c2+(m[du+1]>>8));
                const bot=ofs+(flags&2?c1:f2);
                const ctr=ofs+(flags&2?(other===255?f1:Math.max(f1,f2))+(m[dm+1]>>8):
                    (other===255?c1:Math.min(c1,c2)));
                for(let y=0;y<148;y++,z-=step){
                    this.visits++;
                    if(used[y])continue;
                    const world=z>>16;
                    let pen,s=shade;
                    if(world>=c1 || world<f1){
                        const high=world>=c1;
                        const flat=high?ceil:floor;
                        if(!flat){
                            const skyU=(r[9]-sky[x])&255;
                            pen=art[texBase+128*skyU+clamp(y-10,0,127)];
                            s=0;
                        } else {
                            const t=Math.min(32767,Math.abs(eye-(high?c1:f1))*rec[y]>>7);
                            const fx=(px*8192+t*rx)>>14,fy=~((py*8192+t*ry)>>14);
                            s=clamp(light+(t>>8),0,15);
                            pen=art[flatBase+(flat<<12)+((fy&63)<<6)+(fx&63)];
                        }
                    } else {
                        let desc,v;
                        if(other!==255 && world>=c2 && !skyJoin){
                            desc=du;v=top-world-1;
                        } else if(other!==255 && world<f2){
                            desc=dl;v=bot-world-1;
                        } else {
                            if(!mid && other!==255)continue;
                            desc=dm;v=ctr-world-1;
                            if(other!==255 && (v<0 || v>=(m[dm+1]>>8)))continue;
                        }
                        pen=desc===0x800?0:art[texBase+((m[desc]+(u&m[desc+1]&255))<<7)+(v&127)];
                        if(pen===255 && other!==255 && desc===dm)continue;
                        if(pen===255)pen=0;
                    }
                    this.world++;
                    pixels[y*320+x]=art[0x2000+(s<<8)+pen];
                    used[y]=1;filled++;
                }
                if(other===255)break;
            }
        }
        const damage=r[10]&15,gold=(r[10]>>4)&15;
        for(let i=0;i<256;i++){
            const p=0x1800+4*i;
            let b=art[p],g=art[p+1],red=art[p+2];
            if(damage){
                red+=((255-red)*damage)>>4;g+=(-g*damage)>>4;b+=(-b*damage)>>4;
            } else if(gold){
                red+=((255-red)*gold)>>4;g+=((192-g)*gold)>>4;b+=(-b*gold)>>4;
            }
            this.palette[i]=0xff000000|b<<16|g<<8|red;
        }
        for(let i=0;i<57600;i++)this.rgb[i]=this.palette[pixels[i]];
        return this.rgb;
    }
}
globalThis.D16Raster=Raster;
})();
