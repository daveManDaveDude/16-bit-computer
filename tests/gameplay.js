/* Deterministic input-only playtest. The pilot reads published Glimmer variables.
   It never patches the cartridge, game state or pseudorandom seed. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const {createHash}=require("node:crypto");
require("../web/machine.js");
const cart=require("../build/game.json"),net=require("../build/fabric.json");
function witness(sim, display, k) {
    let commands=0,picture=0;
    for(const w of sim.front) commands=((commands<<3|commands>>>13)^w)&65535;
    const pixels=display.render(sim.front,sim.mode);
    for(let j=0;j<pixels.length;j++) picture=((picture<<1|picture>>>15)^pixels[j])&65535;
    const {pc,a,x,sp,rp,ticks}=sim;
    const cpu={pc,a,x,sp,rp,ticks,ir:sim.rom[pc],steps:sim.steps&65535,errors:0,hold:1,phase:2};
    const video={ticks,commands,cost:sim.lastSteps,count:sim.front.length/2,errors:0};
    const ram={};
    if((ticks%120)===0||ticks<=3) {
        for(const sym of ["score","wave","lives","pilot","state","charge","random"])
            ram[cart.symbols[sym][0]]=sim.ram[cart.symbols[sym][0]];
    }
    return {k,cpu,video,picture,ram};
}
function play(limit=18000) {
    const sim=new G16.Computer(cart,net);
    const display=new G16.Display(cart.art), trace=[],gallery={};
    const value=(name,i=0)=>sim.ram[cart.symbols[name][0]+i];
    let wave=0, maxCost=0,maxObjects=0, score=0, boosts=0, longest=0;
    const inputs=[];
    let reached=false;
    for(let n=0;n<limit;n++) {
        const hero=value("pilot");
        let k=n===0?0:4;
        if(value("state")===2) {
            let nearest=1e9,goal=160;
            if(value("alive")===0&&value("flagship")) {
                goal=value("center");
            } else {
                for(let i=0;i<36;i++) {
                    if(!value("hull",i)) continue;
                    const x=value("ex",i);
                    const dist=Math.abs(x-hero);
                    if(dist<nearest){nearest=dist;goal=x;}
                }
            }
            if(goal<hero-2) k|=1;
            if(goal>hero+2) k|=2;
            if(value("charge")===10 && !value("boost")) k|=8;
        }
        inputs.push(k);
        sim.frame(k);
        trace.push(witness(sim,display,k));
        if(n===0)gallery.title=[sim.mode,sim.front];
        if(n===300)gallery.game=[sim.mode,sim.front];
        if(value("boost")===150&&!gallery.nova)gallery.nova=[sim.mode,sim.front];
        if(value("wave")===3&&value("age")===135)gallery.carrier=[sim.mode,sim.front];
        assert(!sim.halted);
        assert.equal(sim.sp,0);
        assert.equal(sim.rp,1);
        assert.equal(sim.front.length&1,0);
        maxObjects=Math.max(maxObjects,sim.front.length/2);
        maxCost=Math.max(maxCost,sim.lastSteps);
        if(value("wave")!==wave) {
            console.log("wave",value("wave"),"at",n,"score",value("score"),"lives",value("lives"));
            wave=value("wave");
        }
        if(value("boost")===180) boosts++;
        if(value("state")===4) throw Error("Pilot lost all lives at frame "+n);
        score=value("score");
        longest=Math.max(longest,value("chain"));
        if(wave>=4){reached=true;break;}
    }
    console.log({frames:inputs.length,maxCost,maxObjects,score,boosts,longest});
    assert(reached && boosts>0 && score>0 && longest>1);
    assert(maxCost<150000 && maxObjects<255);
    const bytes=Buffer.alloc(cart.rom.length*2);
    cart.rom.forEach((w,i)=>bytes.writeUInt16LE(w,i*2));
    const digest=createHash("sha256").update(bytes).digest("hex");
    const masks=inputs.map(k=>k.toString(16)).join("").match(/.{1,60}/g);
    const demo=[digest,...masks].join("\n")+"\n";
    if(process.argv.includes("--record"))fs.writeFileSync("examples/flight.keys",demo);
    assert.equal(fs.readFileSync("examples/flight.keys","ascii").replaceAll("\r",""),demo,
                 "Demo input changed. Review the flight, then use node tests/gameplay.js --record to update it.");
    fs.writeFileSync("build/flight.bin",Uint8Array.from(inputs));
    fs.writeFileSync("build/flight.json",JSON.stringify(trace));
    fs.writeFileSync("build/scenes.json",JSON.stringify(gallery));
    return inputs;
}
if(require.main===module) play();
module.exports={play,witness};
