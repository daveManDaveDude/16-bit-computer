"use strict";
// One signature covers packed colour indices in the order produced by
// the GPU. The second covers the RGB words delivered to the HDMI encoder.
function signature(g){
    let h=0;
    for(let x=0;x<320;x++)for(let y=0;y<180;y+=4){
        const i=y*320+x;
        h=(h<<5|h>>>27)^(g.pixels[i]|g.pixels[i+320]<<8|g.pixels[i+640]<<16|g.pixels[i+960]<<24);
    }
    return h>>>0;
}

// The full screen is sampled at vertical blank. Include every displayed
// HDMI pixel in scan order, independently of the game's column checksum.
function screen(gpu){
    let hash=0;
    for(let y=0;y<720;y++)for(let x=0;x<1280;x++){
        const v=gpu.rgb[(y>>2)*320+(x>>2)];
        const rgb=((v&255)<<16)|(v&0xff00)|(v>>>16&255);
        hash=(hash<<1)^(hash<0?0x04c11db7:0)^rgb;
    }
    return hash>>>0;
}

module.exports={signature,screen};
