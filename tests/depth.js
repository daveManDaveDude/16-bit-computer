// Synthetic walls for the display sorter and G16 queries. No cartridge needed.
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs");
require("../d16/raster");
const g=new D16Raster(new Uint8Array(0),true);
const vectors=[];
let hits=0;
function geometry(base,denom,numerators) {
    // Cross the positive x axis at base + n/denom, all in one depth bin.
    // Put an opaque wall first, so clipping at that depth still leaves
    // the closer openings. Identical depths must retain their map order.
    const n=numerators.length;
    g.r[1]=n;g.r[7]=8192;g.r[8]=0;
    vectors.push([3,n,0,0,0,0,0,0].join(" "));
    for(const [i,k] of numerators.entries()){
        const wall=[base,-k,base+1,denom-k];
        g.geometry.set(wall,i*4);
        g.opaque[i]=+(i===0);
        wall[0]|=g.opaque[i]<<15;
        vectors.push(wall.reverse().map(v=>(v&65535).toString(16).padStart(4,"0")).join(""));
    }
    g.cull();
    assert.equal(g.count,n);
    vectors.push([2,n,0,0,8192,0,0,n].join(" "));
    for(const query of [false,true]){
        const order=Array.from(numerators.keys());
        if(!query)order.sort((a,b)=>numerators[a]-numerators[b]);
        assert.equal(g.ray(0,0,8192,0,query),n);
        vectors.push([+query,n,0,0,8192,0,n,n].join(" "));
        for(const [i,idx] of order.entries()){
            const expected=[0x8000|idx,base,Math.floor(16384*numerators[idx]/denom)];
            assert.deepEqual([g.ids[i],g.depth[i],g.u[i]],expected);
            vectors.push(expected.join(" "));
            hits++;
        }
    }
}
geometry(10,4,[3,1,1,2]);                  // equal depth, different depth, and map order
geometry(614,8192,[4097,4095,4096]);       // differences smaller than 1/4096 of a unit
geometry(40,128,Array.from({length:64},(_,i)=>127-2*i)); // every insertion moves to slot zero
// When the table is full, a hit between the last two must replace
// the farthest one. Exercise the saturated tail for both ray modes.
const distances=[...Array.from({length:63},(_,i)=>i+1),80,79];
g.r[1]=65;
g.opaque.fill(0);
vectors.push("3 65 0 0 0 0 0 0");
for(const [i,x] of distances.entries()){
    g.geometry.set([x,-1,x,1],4*i);
    const hex=x.toString(16).padStart(4,"0");
    vectors.push("0001"+hex+"7fff"+hex);
}
g.cull();
assert.equal(g.count,65);
vectors.push("2 65 0 0 8192 0 0 65");
for(const query of [false,true]){
    assert.equal(g.ray(0,0,8192,0,query),64);
    vectors.push([+query,65,0,0,8192,0,64,65].join(" "));
    for(let i=0;i<64;i++){
        const idx=i===63?64:i;
        const expected=[0x8000|idx,distances[idx],8192];
        assert.deepEqual([g.ids[i],g.depth[i],g.u[i]],expected);
        vectors.push(expected.join(" "));
        hits++;
    }
}
fs.mkdirSync("build",{recursive:true});
fs.writeFileSync("build/depth-rays.txt",vectors.join("\n")+"\n");
console.log("PASS",hits,"synthetic intersections, depth and texture coordinates");
