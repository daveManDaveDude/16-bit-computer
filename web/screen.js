"use strict";
// 1280 x 720 scanout. Main cells are ten pixels by eighteen. Tiles 128
// and up use four-bit ink. Colour zero there means the cell background.
G16.BeaconDisplay=class BeaconDisplay {
    constructor(data) {
        this.art=data.art;
        this.game=new G16.Display(data.game.art);
        const rgba=v=>(0xff000000|(v&255)<<16|(v&65280)|(v>>16))>>>0;
        this.pens=Uint32Array.from(this.art.pens,rgba);
        this.coast=Uint32Array.from(this.art.coast,rgba);
        this.frame=new Uint32Array(1280*720);
        this.small=new Uint32Array(320*180);
        this.cache=new Uint16Array(5120).fill(0xffff);
        this.reset=true;
        this.arrow=-1;
    }
    render(b){
        const out=this.frame;
        if(b.gameVisible){
            if(b.cartridge)this.small.set(b.cartridge.gpu.rgb);
            else this.game.paint(this.small,b.cpu.front,b.cpu.mode);
            for(let y=0;y<180;y++){
                let k=y*5120;
                for(let x=0;x<320;x++){
                    const v=this.small[y*320+x];
                    out[k++]=v;out[k++]=v;out[k++]=v;out[k++]=v;
                }
                for(let i=1;i<4;i++)out.copyWithin(k+(i-1)*1280,k-1280,k);
            }
            this.reset=true;
            return out;
        }
        const {face,icons,wallpaper,pointer}=this.art;
        const palette=16*(b.settings&3),pen=this.pens;
        const fresh=this.reset||this.settings!==b.settings||this.mounted!==b.mounted;
        const prevX=this.arrow&2047,prevY=this.arrow>>11;
        for(let a=0;a<5120;a++){
            const v=b.screen[a],x=(a&127)*10,y=(a>>7)*18;
            if(!fresh&&this.cache[a]===v&&
                (this.arrow<0||x>=prevX+32||x+10<=prevX||y>=prevY+44||y+18<=prevY))continue;
            this.cache[a]=v;
            const g=v&255,large=g>=32&&g<128&&!(v&0x3000),ink=v>>8&15;
            const attr=large?(ink===15?0x3f:ink===14?0x51:0xb0+ink):v>>8;
            const fg=pen[palette+(attr&15)],bg=pen[palette+(attr>>4)];
            for(let j=0;j<18;j++){
                let k=(y+j)*1280+x;
                if(g===0){
                    const pos=((y+j)>>2)*320;
                    for(let i=0;i<10;i++){
                        const h=b.settings&4||!b.mounted?3:wallpaper[pos+((x+i)>>2)];
                        out[k++]=this.coast[palette+h];
                    }
                }else if(g>=128){
                    let pos=(g-128)*180+j*10;
                    for(let i=0;i<10;i++){
                        const colour=icons[pos++];
                        out[k++]=colour?this.pens[colour]:bg;
                    }
                }else{
                    const gy=large?(j>>1)+(v&0x8000?9:0):j;
                    const bits=face[g*16+Math.min(15,Math.max(0,gy-1))];
                    for(let i=0;i<10;i++){
                        const gx=large?(i>>1)+(v&0x4000?5:0):i;
                        const bit=7-Math.min(7,Math.max(0,gx-1));
                        const valid=g<32||(gx>0&&gx<9);
                        out[k++]=valid&&(bits>>bit&1)?fg:bg;
                    }
                }
            }
        }
        this.mounted=b.mounted;
        this.reset=false;
        this.settings=b.settings;
        this.arrow=-1;
        if(b.mx<1280&&b.my<720){
            this.arrow=b.my<<11|b.mx;
            const scale=b.settings&16?1:0;
            for(let y=0;y<(22<<scale)&&y+b.my<720;y++)
                for(let x=0;x<(16<<scale)&&x+b.mx<1280;x++){
                    const c=pointer[(y>>scale)*16+(x>>scale)];
                    if(c)out[(y+b.my)*1280+x+b.mx]=pen[c===1?0:c===2?15:13];
                }
        }
        return out;
    }
};
