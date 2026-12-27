"use strict";
// Integer reference for the eight hardware voices. The browser caches
// the 48 kHz stereo waveforms and starts them only on a G16 SFX write.
G16.effectPCM=function(id) {
    const k=id-1;
    if(!Number.isInteger(k)||k<0||k>7)return null;
    const bits=[12,12,13,14,14,14,13,15][k];
    let pitch=[391468,149000,62000,55000,77000,45500,178000,116000][k];
    const slide=[-88,-29,-6,-3,9,17,47,-3][k];
    const length=1<<bits, left=new Int16Array(length),right=new Int16Array(length);
    let phase=k===5?0:0x400000,noise=0xabc1^(k*0x2492),pole=0;
    for(let age=0;age<length;age++){
        const raw=phase>>>15;
        const triangle=raw<256?raw-128:383-raw;
        let wave=triangle;
        if(k===0)wave>>=1;
        if(k>=1&&k<=3)wave=(pole>>8)+(triangle>>2);
        if(k===5)wave=(phase<<8)>>24;
        const volume=age<32?age*8:255-(age>>>(bits-8));
        const level=wave*volume>>3, soft=level-(level>>2);
        left[age]=k===2||k===5?soft:level;
        right[age]=k===1||k===6?soft:level;
        const v=(noise<<16)>>17;
        pole+=(v-pole)>>(k===1?1:k===2?2:4);
        for(let i=0;i<8;i++){
            const next=(noise>>15^noise>>13^noise>>12^noise>>10)&1;
            noise=(noise*2+next)&65535;
        }
        phase=(phase+pitch)&0xffffff;
        pitch+=slide;
    }
    return {left,right,length,rate:48000};
};
