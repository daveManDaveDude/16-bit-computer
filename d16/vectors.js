// Record the commands reaching the column renderer, and the expected physical
// colour indices. These files are local derivatives of the selected IWAD.
"use strict";
const fs=require("fs"),path=require("path"),d=require("./machine")(),g=d.gpu;
const dest=path.resolve(__dirname,"../build/d16");
const cases=[];
const bytes=a=>new Uint8Array(a.buffer,a.byteOffset,a.byteLength);
function vector(keys,mouse,level){
    d.run(keys,mouse,level,true);
    const registers=Uint16Array.from(g.r);
    cases.push(bytes(registers),g.bytes.slice(0x140000,0x149000),g.pixels.slice());
}
for(let m=1;m<=9;m++)vector(0,0,m);
vector(0,0,1);
vector(0,-107,0);
vector(0,364,0);
vector(0,279,0);
vector(0,-141,0);
fs.writeFileSync(dest+"/frames.bin",Buffer.concat(cases));
