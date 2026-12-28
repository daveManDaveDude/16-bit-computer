"use strict";
const fs=require("node:fs"),{game,dest,resident}=require("./fixtures"),g=game.gpu;
let lines=[],tests=0,checks=0,seed=123;
const rand=()=> (seed=seed*16807%2147483647);
if(resident){
    // At a positive crossing the point is on a forward-facing ray.
    // Its dot product with the heading is positive, so the ideal cross
    // products at the two edges of its group straddle zero, up to the
    // ray rounding error. Bound that error for every supported heading.
    const sine=a=>g.mem[0x400+(a&1023)]<<16>>16;
    let worst=0;
    for(let a=0;a<1024;a++){
        const c=sine(a+256),s=sine(a);
        const ix=s*13107>>13, iy=-(c*13107>>13);
        let gx=(c<<8)-160*ix+(ix>>1),gy=(s<<8)-160*iy+(iy>>1);
        for(let x=0;x<320;x++,gx+=ix,gy+=iy){
            const rx=gx>>8,ry=gy>>8,u=2*x-319;
            if(rx*c+ry*s<=0)throw Error("non-forward ray");
            worst=Math.max(worst,Math.abs(320*(rx-c)-u*s)+Math.abs(320*(ry-s)+u*c));
        }
    }
    // Coordinates are signed 16-bit. The limits use units of 32768,
    // a factor of four, and discard <8 more units in both products.
    if(4*worst+8*320>=32*320)throw Error("section guard too small");
    console.log("All 327680 rays within section guard. Bound",4*worst/320+8,"of 32.");
}
function run(type,rx,ry,section=false){
    const r=g.r, n=type===1?r[1]:r[1]+r[2];
    let count=0;
    if(type===2||type>=8)g.cull();
    else count=g.ray(r[4],r[5],rx,ry,type===1);
    lines.push([type,n,r[4],r[5],rx,ry,count,section?-1:g.count].join(" "));
    for(let j=0;j<count;j++){
        lines.push([g.ids[j],g.depth[j],g.u[j]].join(" "));
        checks++;
    }
    tests++;
}
for(let m=1;m<=9;m++){
    game.run(0,0,m,false);
    g.load(true);
    const r=g.r,base=m<<16;
    lines.push([3,r[1]+r[2],0,0,0,0,0,0].join(" "));
    for(let i=0;i<r[1]+r[2];i++){
        const p=i<r[1]?base+256+16*i:0xa0000+16*(i-r[1]);
        let v="";
        for(let j=3;j>=0;j--)v+=(g.mem[p+j]&(i>=r[1]&&!j?32767:65535)).toString(16).padStart(4,"0");
        lines.push(v);
    }
    run(2,r[7],r[8]);
    for(let i=0;i<12;i++)run(0,r[7]+(r[8]*(i-6)>>3),r[8]-(r[7]*(i-6)>>3));
    for(let i=0;i<8;i++)run(1,rand()%8000-4000,rand()%8000-4000);
    if(resident){
        // Keep the oracle's full list for every ray. Only the RTL sees
        // an eight-way section number and drops candidates early.
        const ix=r[8]*13107>>13, iy=-(r[7]*13107>>13);
        let gx=(r[7]<<8)-160*ix+(ix>>1),gy=(r[8]<<8)-160*iy+(iy>>1);
        for(let x=0;x<320;x++,gx+=ix,gy+=iy){
            if(x%40===0)run(8+x/40,r[7],r[8],true);
            run(0,gx>>8,gy>>8,true);
        }
        if(m===1){
            // A real Hangar camera position. At column 276 an opening
            // is closer than an opaque wall. Both truncate to 614.
            r[4]=556;r[5]=2107;
            r[7]=g.mem[0x400+289];r[8]=g.mem[0x400+33];
            run(2,r[7],r[8]);
            run(0,9224,-4196);
            if(g.ids[0]!==412||g.ids[1]!==409||g.depth[0]!==614||g.depth[1]!==614)
                throw Error("incorrect depth order beside the blue steps");
        }
    }
}
fs.writeFileSync(dest+"/rays.txt",lines.join("\n")+"\n");
console.log(tests,"rays and culls,",checks,"ordered intersections");
