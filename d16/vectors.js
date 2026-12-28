// Record the commands reaching the column renderer, and the expected physical
// colour indices. These files are local derivatives of the selected IWAD.
"use strict";
const fs=require("node:fs"),{game:d,dest,resident}=require("./fixtures"),g=d.gpu;
const cases=[];
const bytes=a=>new Uint8Array(a.buffer,a.byteOffset,a.byteLength);
function vector(keys,mouse,level){
    d.run(keys,mouse,level,true);
    save();
}
function save(){
    const registers=Uint16Array.from(g.r);
    cases.push(bytes(registers),g.bytes.slice(0x140000,0x149000),g.pixels.slice());
}
for(let m=1;m<=9;m++)vector(0,0,m);
vector(0,0,1);
vector(0,-107,0);
vector(0,364,0);
vector(0,279,0);
vector(0,-141,0);
// Sweep through different columns, occluders and heights on each map.
if(resident)for(let m=1;m<=9;m++){
    vector(0,0,m);
    for(let i=0;i<12;i++)vector(0,83+i*7,0);
}
if(resident){
    // Column 276 used to draw the blue sector through the floor.
    // Recreate the geometry without any of the player's RAM or sprites.
    d.run(0,0,1,false);
    g.r.set([0,0,556,2107,41,g.mem[0x400+289],g.mem[0x400+33],33],2);
    g.picture();
    save();
}
fs.writeFileSync(dest+"/frames.bin",Buffer.concat(cases));
