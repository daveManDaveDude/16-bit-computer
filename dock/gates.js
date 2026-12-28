// Execute both sides of the supervisor hand-off. Each machine keeps its
// original processor and eight MiB for the duration of this test. The
// Verilog receiver and the standalone ISA vectors are separate oracles.
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs");
require("../web/machine.js");
require("../web/beacon.js");
require("../d16/machine.js");
require("./machine.js");
const fabric=require("../build/fabric.json");
const desk={...require("../build/beacon-os.json"),...require("../build/dock/beacon.json"),
    slot:{rom:require("../build/dock/game.json"),image:fs.readFileSync("build/dock/logical.bin")}};
const vector=fs.readFileSync("build/dock/test.txt","ascii").trim().split(/\s+/).map(Number);
class Checked extends G16.Resident {
    enter(mode){
        if(this.cartridge){
            assert.equal(mode,0);
            assert(this.cpu.halted);
            this.exits=(this.exits||0)+1;
        }
        super.enter(mode);
    }
}
const pair=[new Checked(desk,fabric),new Checked(desk,fabric,null,{engine:"gates"})];
pair[1].cpu.step=()=>assert.fail("Instruction emulator called from the gate machine");
const processors=pair.map(b=>b.cpu),stores=pair.map(b=>b.ram);
function draw(...args){
    for(const [i,b] of pair.entries()){
        b.frame(...args);
        assert.equal(b.cpu,processors[i]);
        assert.equal(b.ram,stores[i]);
        if(b.cartridge){
            assert.equal(b.cartridge.cpu,b.cpu);
            assert.equal(b.cartridge.gpu.bytes.buffer,b.ram.buffer);
        }
    }
    const [a,b]=pair;
    for(const k of ["a","x","pc","sp","rp","aux","lastSteps","steps","ticks","halted",
                    "rom","ram","stack","returns","front","sound","output","stats"])
        assert.deepEqual(a.cpu[k],b.cpu[k],"CPU "+k);
    for(const k of ["screen","back","ram","settings","total","mode","loads","exits"])
        assert.deepEqual(a[k],b[k],"Beacon "+k);
}
function key(code){draw(65535,65535,0,code);}
function play(menu){
    for(let i=0;i<vector[5];i++){
        // The first frame follows the desktop's yield and has neutral inputs.
        if(i)for(const b of pair)b.nextInput=vector.slice(6+5*i,10+5*i);
        draw();
        const [a,b]=pair.map(machine=>machine.cartridge);
        assert(a&&b);
        assert.equal(pair[0].editorValue("reboot"),4);
        assert.deepEqual(a.events,b.events);
        for(const k of ["r","pixels","rgb"])assert.deepEqual(a.gpu[k],b.gpu[k],"GPU "+k);
        const stem="build/dock/f"+i;
        assert.deepEqual(Buffer.from(b.cpu.ram.buffer),fs.readFileSync(stem+".ram"));
        assert.deepEqual(Buffer.from(b.gpu.rgb.buffer),fs.readFileSync(stem+".rgba"));
    }
    for(const b of pair)b.nextInput=menu?[128,0,0,0]:[0,0,0,5];
    draw();draw();
    assert.equal(pair[1].mode,0);
    assert.equal(pair[1].loads,1);
    assert.equal(pair[1].exits,menu?1:2);
}
draw();draw();
const length=pair[0].editorValue("length");
key(88);key(16);key(24);
assert.equal(pair[0].editorValue("length"),0);
key(26);
assert.equal(pair[0].editorValue("length"),length+1);
for(const menu of [true,false]){
    if(menu)draw(1110,673,128);else key(30);
    play(menu);
    assert.equal(pair[0].editorValue("length"),length+1);
    assert(pair[0].editorValue("changed"));
    console.log("PASS",menu?"dock click and menu exit":"F4 and F12","preserved pending edit");
}
key(26);
assert.equal(pair[0].editorValue("length"),length);
console.log("PASS",pair[1].total,"instructions through",pair[1].cpu.fabric.net.gates.length,"NANDs, including undo after both returns.");
