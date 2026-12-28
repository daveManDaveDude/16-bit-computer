"use strict";
const d=require("./machine")(),c=d.cpu,g=d.gpu;
const name=process.argv[2];
if(!["cases","hangar","episode"].includes(name)||process.stdout.isTTY)
    throw Error("Binary output. Use python -m d16.check to run these tests.");
const recorded=name==="cases"?null:require(name==="hangar"?"../build/d16/playtest.json":"../build/d16/episode.json");
// The first frame after power-up is neutral. Inputs latch at its SHOW.
const cases=recorded?[[0],...recorded.map(f=>[f.keys,f.mouse,0,0,f.signature])]:
    [[0],[64,12],[1,14],[1,0],[0,0,2],[1,0],[0,0,6],[65,-39],[0,0,8],[0,0,3],[0,0,4],[0,0,5],[0,0,7],[0,0,9],
    [0,0,0,1],[8192],[0,0,1],[0,0,0,2],[4096],[2],[8],[128],[0,0,0,3],[64,-64],[0,0,0,3],[16384]];
const step=d.step.bind(d);
let trace;
d.step=()=>{
    trace=(trace<<3|trace>>>29)^(c.rom[c.pc]<<16|c.a);
    return step();
};
const write=a=>new Uint8Array(a.buffer,a.byteOffset,a.byteLength);
async function emit(){
    const n=Math.min(cases.length,Number(process.argv[3])||cases.length);
    for(const [keys,mouse=0,warp=0,command=0,want] of cases.slice(0,n)){
        trace=0;
        d.run(keys,mouse,warp,true,command);
        let hash=0;
        for(let x=0;x<320;x++)for(let y=0;y<180;y+=4){
            const i=y*320+x;
            hash=(hash<<5|hash>>>27)^(g.pixels[i]|g.pixels[i+320]<<8|g.pixels[i+640]<<16|g.pixels[i+960]<<24);
        }
        if(want!==undefined && want!==hash>>>0)throw Error("Replaying a different cartridge");
        const record=Buffer.concat([write(new Uint32Array([keys,mouse,warp,command,hash,c.lastSteps,trace])),write(c.ram),write(g.rgb)]);
        if(!process.stdout.write(record))await new Promise(resolve=>process.stdout.once("drain",resolve));
    }
}
emit().catch(e=>{console.error(e);process.exitCode=1;});
