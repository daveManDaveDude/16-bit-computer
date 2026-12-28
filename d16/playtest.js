// Exercise the episode through the same input ports used on the board. No
// teleport, memory editing or accelerated collision shortcuts.
"use strict";
const fs=require("fs"),path=require("path"),assert=require("assert");
const d=require("./machine")(),g=d.gpu,frames=[];
const folder=path.resolve(__dirname,"../build/d16");
const episode=process.argv.includes("--episode");
const stem=episode?"episode":"hangar";
// Digests of the consecutive frame-store signatures read on the Tang.
// This anchor catches a matching regression in both simulated devices.
const measured={
    hangar:"c5096a0adc24a46b68c9234395a4f857f7eee0d65248bc7a8e3180c732aebd5e",
    episode:"329accc60f1677090c2a282d08ff352293cb7bb00233ad2b999f473f891da9ad"
};
const levels=[],exits=[];
let maxSprites=0,maxHits=0,maxSteps=0,peakObjects=0;
function signature() {
    let h=0;
    for(let x=0;x<320;x++)for(let y=0;y<180;y+=4){
        const i=y*320+x;
        h=(h<<5|h>>>27)^(g.pixels[i]|g.pixels[i+320]<<8|g.pixels[i+640]<<16|g.pixels[i+960]<<24);
    }
    return h>>>0;
}
let exited=false,dead=false,atDoor=false,totalShots=0;
const input=fs.readFileSync(path.join(__dirname,stem+".keys"),"utf8").split(/\r?\n/);
for(const line of input){
    if(!line.trim() || line.startsWith("#"))continue;
    const [count,keys,turn=0]=line.split(",").map(Number);
    assert(Number.isInteger(count)&&count>0&&Number.isInteger(turn)&&Math.abs(turn)<=127);
    assert(Number.isInteger(keys)&&keys>=0&&keys<65536&&!(keys&16384));
    for(let i=0;i<count;i++){
        let mouse=i===0?turn:0;
        const mask=frames.length?keys:keys|32768;
        d.run(mask,mouse);
        assert(!d.cpu.halted && d.cpu.sp===0 && d.cpu.rp===1);
        assert(d.get("overlays")<=96);
        assert(d.get("lines")+d.get("sprites")<2048);
        assert(d.get("objects")<=448 && d.get("actors")<=208);
        assert(d.get("psec")>=0&&d.get("psec")<d.get("sectors"));
        maxSprites=Math.max(maxSprites,d.get("sprites"));
        maxHits=Math.max(maxHits,g.maxHits);
        maxSteps=Math.max(maxSteps,d.cpu.lastSteps);
        peakObjects=Math.max(peakObjects,d.get("objects"));
        if(d.get("level")!==levels.at(-1))levels.push(d.get("level"));
        if(d.get("inter")===1){
            exits.push(d.get("nextmap"));
            console.log("Frame",frames.length+1,"E1M"+d.get("level"),"kills",d.get("kills"),
                "health",d.get("health"),"next",d.get("nextmap"));
        }
        if(d.get("health")===0)dead=true;
        if(d.get("moving"))atDoor=true;
        if(d.get("inter"))exited=true;
        if(d.events.includes(1))totalShots++;
        const out={keys:mask,mouse,signature:signature(),level:d.get("level"),
            x:d.get("px"),y:d.get("py"),angle:d.get("ang"),kills:d.get("kills"),
            health:d.get("health"),ammo:d.get("ammo"),events:d.events.slice()};
        frames.push(out);
        if((!episode&&[1,160,163,254,329,432].includes(frames.length))||
           (episode&&(d.get("inter")===1||[200,1250,2784,3950,5035,6012,8174,10065,10380,10780].includes(frames.length))))
            fs.writeFileSync(folder+"/"+(episode?"episode":"run")+frames.length+".rgba",new Uint8Array(g.rgb.buffer));
    }
}
const kills=Math.max(...frames.map(f=>f.kills));
assert(!dead && atDoor && kills>=4 && exited);
if(episode){
    assert.deepEqual(levels,[1,2,3,9,4,5,6,7,8]);
    assert.deepEqual(exits,[2,3,9,4,5,6,7,8,1]);
    assert.equal(d.get("bosses"),0);
    assert.equal(d.get("inter"),1);
    assert.equal(d.get("skill"),1);
    assert.equal(d.get("saved"),0);
    assert.equal(frames.length,11088);
    console.log("Completed all nine maps in",frames.length,"frames.",maxSprites,"peak sprites,",
        maxHits,"peak intersections,",peakObjects,"peak objects,",maxSteps,"peak G16 instructions.");
}else{
    assert.deepEqual(levels,[1,2]);
    assert.deepEqual(exits,[2]);
    assert.equal(frames.length,603);
    assert(totalShots>10 && d.get("ammo")!==50);
    console.log("Completed Hangar in",frames.length,"frames with",kills,"kills and",
        totalShots,"pistol shots.",d.get("health"),"health,",d.get("ammo"),"bullets carried into E1M2.");
}
const signatures=Buffer.alloc(frames.length*4);
frames.forEach((f,i)=>signatures.writeUInt32LE(f.signature,i*4));
const digest=require("node:crypto").createHash("sha256").update(signatures).digest("hex");
assert.equal(digest,measured[stem],"The picture sequence changed since the measured Tang run");
console.log("Matched the Tang recording",digest);
fs.writeFileSync(folder+(episode?"/episode.json":"/playtest.json"),JSON.stringify(frames));
