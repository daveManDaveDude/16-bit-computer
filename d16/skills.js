// Select maps through the menu. The only changes to state are G16 inputs.
"use strict";
const assert=require("node:assert/strict"),game=require("./machine");
const d=game(),g=d.gpu;
const get=k=>d.get(k);
let maxObjects=0,maxActors=0;
function tick(keys=0,command=0,paint=false,turn=0){
    d.run(keys,turn,0,paint,command);
    assert(!d.cpu.halted && d.cpu.sp===0 && d.cpu.rp===1);
    assert(get("lines")+get("sprites")<=2048);
    assert(get("overlays")<=96);
}
function tap(keys){
    tick(keys);
    tick();
}
function select(map,skill){
    tap(4096); // P
    assert.equal(get("paused"),1);
    tap(2);
    for(let i=0;i<8 && get("menuplane")!==map;i++)tap(8);
    assert.equal(get("menuplane"),map);
    tap(2);
    for(let i=0;i<2 && get("menuskill")!==skill;i++)tap(8);
    assert.equal(get("menuskill"),skill);
    tap(128); // Enter
    assert.equal(get("level"),map);
    assert.equal(get("skill"),skill);
    assert.equal(get("paused"),0);
    assert.equal(get("gun"),2);
    assert.equal(get("ammo"),50);
    // Independently count the objects selected by this difficulty mask.
    const base=map*65536;
    let objects=0,actors=0;
    for(let i=0;i<g.mem[base+6];i++){
        const obj=base+0x6000+8*i;
        if(g.mem[obj+6]&skill){
            objects++;
            if(g.mem[obj+4])actors++;
        }
    }
    assert.equal(get("objects"),objects);
    assert.equal(get("actors"),actors);
    assert(objects<=448 && actors<=208);
    maxObjects=Math.max(maxObjects,objects);
    maxActors=Math.max(maxActors,actors);
}
function world(){
    const keys=["level","skill","px","py","ang","frame","psec","health","armour","gun","ammo","rng",
                "objects","actors","bosses","sprites","kills","sectors","lines"];
    const n=get("lines"),s=get("sectors");
    // The two different confirmation messages occupy the top line. Once
    // they expire, compare all 57,600 pixels after the same input stream.
    const snap={values:keys.map(get),geometry:g.geometry.slice(0,n*4),solid:g.opaque.slice(0,n),
        sectors:g.mem.slice(0xa4000,0xa4000+s*4),pixels:g.pixels.slice(320*16)};
    for(let i=0;i<40;i++)tick(i<6?4:i<10?64:0,0,i===39);
    snap.later=g.rgb.slice();
    return snap;
}
tick();
assert.equal(get("skill"),2);
tick(0,2); // F9 with an empty slot
assert.equal(get("saved"),0);
for(const skill of [1,2,4]){
    for(let map=1;map<=9;map++){
        select(map,skill);
        tick(0,1,true); // F6
        assert.equal(get("saved"),1);
        const saved=world();
        select(map%9+1,skill===4?1:skill*2);
        tick(64);
        tick(0,2,true); // F9 while a different map and skill are active
        const restored=world();
        for(const key in saved)assert.deepEqual(restored[key],saved[key],"E1M"+map+" skill "+skill+" "+key);
    }
}
console.log("Verified 27 menu selections and cross-map checkpoints.",maxObjects,"peak objects,",maxActors,"peak actors.");

// A second route exercises ordinary play outside the two recordings.
// Send buttons, mouse movements and commands through the regular ports.
// Each run crosses the 16-bit display tick rollover at least once.
function endurance(){
    let seed=0x54ad90c9, frames=0, saves=0, loads=0, deaths=0, respawns=0;
    let maxSegments=0, maxHits=0, maxSteps=0;
    function next(limit){
        seed=(Math.imul(seed,1664525)+1013904223)>>>0;
        return Math.floor(seed*limit/4294967296);
    }
    function play(keys=0,turn=0,command=0){
        const health=get("health"), before=d.cpu.ticks;
        tick(keys,command,true,turn);
        frames++;
        assert.equal(d.cpu.ticks,(before+1)&65535);
        assert(get("psec")>=0 && get("psec")<get("sectors"));
        assert(get("ang")>=0 && get("ang")<1024);
        assert(get("health")>=0 && get("health")<=200);
        assert(get("armour")>=0 && get("armour")<=200);
        assert(get("gun")>=1 && get("gun")<=6);
        for(let i=0;i<4;i++)assert(d.get("ammo",i)>=0 && d.get("ammo",i)<=d.get("cap",i));
        if(!get("health") && health)deaths++;
        if(get("health") && !health)respawns++;
        maxSegments=Math.max(maxSegments,get("lines")+get("sprites"));
        maxHits=Math.max(maxHits,g.maxHits);
        maxSteps=Math.max(maxSteps,d.cpu.lastSteps);
        assert(maxHits<=64);
    }
    for(const skill of [4,2,1])for(let map=1;map<=9;map++){
        play();
        select(map,skill);
        let keys=0, turn=0;
        for(let i=0;i<2500;i++){
            if(!get("health")||get("inter")){
                play(get("prev")&192 ? 0 : 128);
            }else if(i%1000===0){
                play(0,0,1);
                assert.equal(get("saved"),1);
                saves++;
            }else if(i===900 || i===1900 || i===2400){
                play(0,0,2);
                assert.equal(get("level"),map);
                assert.equal(get("skill"),skill);
                loads++;
            }else if(i===400 || i===2100){
                const state=()=>["frame","health","armour","px","py","ang","kills","ammo","rng"].map(get);
                const before=state();
                tap(4096);
                for(let j=0;j<4;j++)play(0,36);
                assert.deepEqual(state(),before);
                tap(4096);
            }else{
                if(i%16===0){
                    keys=[1,1,1,1,1,2,0,0][next(8)] | [0,0,0,0,16,32][next(6)] |
                         (next(3)?256:0) | (next(3)?64:0);
                    turn=next(3)===0 ? next(15)-7 : 0;
                }
                const delta=i%61===13 ? next(255)-127 : turn;
                const mask=keys | (i%21===5?128:0) | (i%88===9?8192:0) |
                           (i%231===0?(next(6)+1)<<9:0);
                play(mask,delta,i%249===26?3:0);
            }
        }
        console.log("E1M"+map,"skill",skill,frames,"stress frames,",deaths,"deaths");
    }
    assert(frames>65536 && saves>=27 && loads>=27 && deaths>0 && respawns>0);
    console.log("PASS", {frames,saves,loads,deaths,respawns,maxSegments,maxHits,maxSteps});
}
if(process.argv.includes("--endurance"))endurance();
