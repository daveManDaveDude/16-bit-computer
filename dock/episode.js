// Replay the same keys on one resident G16. Render each display list
// twice. The earlier integer-depth renderer must still match the Tang
// recording before we compare the corrected picture.
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),crypto=require("node:crypto");
require("../web/machine.js");
require("../web/beacon.js");
require("../d16/machine.js");
require("./machine.js");
const path="build/dock/";
const screens=process.argv.includes("--screens")?[]:null;
const pixels=process.argv.includes("--pixels");
if(pixels&&process.stdout.isTTY)throw Error("Run through python -m dock.graphics --episode");
const log=pixels?console.error:console.log;
function stream(gpu){
    // Use the same register and mutable data layout as d16/vectors.js.
    // Write one frame at a time without building a gigabyte of fixtures.
    const regs=Buffer.from(Uint16Array.from(gpu.r).buffer);
    if(require("node:os").endianness()!=="LE")regs.swap16();
    for(const bytes of [regs,gpu.bytes.subarray(0x140000,0x149000),gpu.pixels]){
        for(let at=0;at<bytes.length;)at+=fs.writeSync(1,bytes,at,bytes.length-at);
    }
}
const {signature,screen}=require("./frame");
const data={...require("../build/beacon-os.json"),...require("../build/dock/beacon.json"),
    slot:{rom:require("../build/dock/game.json"),image:fs.readFileSync(path+"logical.bin")}};
const b=new G16.Resident(data,require("../build/fabric.json"));
b.frame();b.frame();
const length=b.editorValue("length");
b.frame(undefined,undefined,0,88);
b.frame(undefined,undefined,0,30);
b.frame();
const cartridge=b.cartridge;
assert(cartridge&&cartridge.cpu===b.cpu);
const hashes=Buffer.alloc(11088*4),route=[],exits=[];
const original=new D16Raster(cartridge.gpu.bytes);
const revised=Buffer.alloc(hashes.length);
let corrected=0,changedPixels=0;
let menus=0,steps=0,shots=0;
for(const line of fs.readFileSync("d16/episode.keys","utf8").split(/\r?\n/)){
    if(!line.trim()||line.startsWith("#"))continue;
    const [count,keys,turn=0]=line.split(",").map(Number);
    assert(Number.isInteger(count)&&count>0&&Number.isInteger(keys)&&keys>=0&&keys<65536);
    for(let k=0;k<count;k++){
        const mask=route.length?keys:keys|32768,dx=k?0:turn;
        b.nextInput=[mask,dx];
        while(!b.advance())assert.equal(b.mode,4);
        const g=b.cartridge,at=route.length;
        assert.equal(g,cartridge);
        assert(g.get("health")>0);
        const h=signature(g.gpu);
        if(pixels)stream(g.gpu);
        if(g.get("paused"))assert.equal(at,++menus);
        original.r.set(g.gpu.r);
        original.load();
        original.picture();
        const before=signature(original);
        hashes.writeUInt32LE(before,at*4);
        revised.writeUInt32LE(h,at*4);
        if(before!==h){
            corrected++;
            for(let i=0;i<57600;i++)changedPixels+=+(original.pixels[i]!==g.gpu.pixels[i]);
        }
        if(screens)screens.push([mask,dx,h,screen(g.gpu),g.get("level")]);
        steps+=g.cpu.lastSteps;
        if(g.events.includes(1))shots++;
        route.push([mask,dx,h].join(" "));
        if(g.get("inter")===1){
            exits.push(g.get("nextmap"));
            log("Frame",at+1,"level",g.get("level"),"next",g.get("nextmap"),"health",g.get("health"));
        }
    }
}
assert.deepEqual(exits,[2,3,9,4,5,6,7,8,1]);
assert.equal(menus,5);
assert.equal(route.length,11088);
assert.equal(cartridge.get("bosses"),0);
assert.equal(cartridge.get("inter"),1);
// E863 and 1A9F use integer ordering. Frames 2..6 are the new menu.
// Verify those two baselines before checking sub-unit ordering.
assert.equal(crypto.createHash("sha256").update(hashes.subarray(0,4)).update(hashes.subarray(24)).digest("hex"),
             "0da3272544f9fb117b3710bfe5067ca5c221a181ffdfc168c66300856bd75a1c");
assert.equal(crypto.createHash("sha256").update(hashes).digest("hex"),
             "61682266d856962d09076701022cff8d167439177dad698e142c98e87f9a7f04");
const digest=crypto.createHash("sha256").update(revised).digest("hex");
// An unrounded intersection sort gave this digest across the nine maps.
// Check the count too, so an accidental loss of the old reference cannot pass.
assert.equal(digest,"497bd0f4e1030a3776b2c06ded004d55045f19deffb884ffc16d8a4c0d2e5d23");
assert.deepEqual([corrected,changedPixels],[1815,98272]);
log("Ordered depth",digest,corrected,"frames corrected,",changedPixels,"pixels changed");
b.nextInput=[0,0,0,5];b.frame();b.frame();
assert.equal(b.mode,0);
assert.equal(b.editorValue("length"),length+1);
b.frame(undefined,undefined,0,26);
assert.equal(b.editorValue("length"),length);
if(!pixels)fs.writeFileSync(path+"episode.txt",route.join("\n")+"\n");
if(screens)fs.writeFileSync(path+"screens.txt",screens.map(s=>s.join(" ")).join("\n")+"\n");
log("PASS",steps,"G16 instructions,",shots,"frames with pistol fire, all nine maps, F12 and undo.");
log("The integer-depth baseline matches E863 gameplay and all 11,088 1A9F pictures.");
