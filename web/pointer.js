// Pointer carried on KEYS and INPUT, exactly as the UART peripheral samples it.
"use strict";
G16.Pointer=class Pointer {
    constructor(){this.clear();}
    clear(){
        this.point=this.mask=this.pending=this.pressed=this.cooldown=0;
        this.scroll=[];
    }
    move(x,y) {
        x=Math.max(0,Math.min(319,Math.floor(x)));
        y=Math.max(0,Math.min(179,Math.floor(y)));
        this.point=1+x+320*y;
    }
    button(n,down) {
        const key=[128,8,32][n]||0;
        if(down){
            this.mask|=key;
            this.pending|=key;
            if(key===128)this.pressed=this.point;
        }else this.mask&=~key;
    }
    wheel(delta) {
        if(delta&&this.scroll.length<12)this.scroll.push(delta<0?1:2);
    }
    sample(cpu) {
        const p=this.pressed||this.point;
        cpu.keys|=(p&255)<<8|this.mask|this.pending;
        cpu.aux=(cpu.aux&255)|(p&0xff00);
        this.pending=this.pressed=0;
        if(this.cooldown)this.cooldown--;
        else if(this.scroll.length){
            cpu.keys|=this.scroll.shift();
            this.cooldown=2;
        }
    }
};
