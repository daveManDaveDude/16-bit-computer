// Run complete game frames through the original 5,175 NAND processor.
// Each machine has its own bus and memory. The second cannot call CPU.step().
"use strict";
const assert=require("node:assert/strict"),create=require("./machine");
const fast=create(),gates=create();
gates.cpu.step=()=>assert.fail("Gate simulation called the instruction emulator");
const single=gates.step.bind(gates);
gates.step=()=>single(true);
const cases=[
    [0],[65,12],[16,-23,0,true,1],[1],[0,0,2],[0,0,0,true,2],[8192],[4096]
];
function compare(args,log){
    fast.run(...args);gates.run(...args);
    for(const k of ["a","x","pc","sp","rp","aux","lastSteps","steps","ticks","halted",
                     "ram","stack","returns","front","sound","output","stats"]){
        assert.deepStrictEqual(gates.cpu[k],fast.cpu[k],"G16 divergence in "+k);
    }
    for(const k of ["r","bytes","pixels","rgb"])assert.deepStrictEqual(gates.gpu[k],fast.gpu[k],k);
    assert.deepStrictEqual(gates.events,fast.events,"SFX");
    for(const k of ["mode","ptr","arg","product","op1"])
        assert.equal(gates[k],fast[k],"Device discrepancy in "+k);
    if(log)console.log("Frame",fast.cpu.ticks,"E1M"+fast.get("level"),fast.cpu.steps,"instructions, complete memory agrees");
}
if(process.argv.includes("--episode")){
    // Drive a fresh pair of machines only with inputs. No CPU bus trace
    // or device responses from the instruction model enter the gate run.
    const frames=require("../build/d16/episode.json");
    assert.equal(frames.length,11088);
    for(const [i,f] of frames.entries()){
        compare([f.keys,f.mouse],i===0||(i+1)%100===0||i===frames.length-1||frames[i-1].level!==f.level);
        for(const k of ["health","ammo","level","kills"])assert.equal(gates.get(k),f[k]);
        assert.deepStrictEqual(gates.events,f.events);
    }
    assert.equal(gates.cpu.steps,509295600);
    assert.equal(gates.get("bosses"),0);
    assert.equal(gates.get("inter"),1);
}else{
    for(const args of cases)compare(args,true);
    assert.equal(fast.get("level"),1);
    assert.equal(fast.get("saved"),1);
    assert.equal(fast.get("ammo"),49);
    assert.equal(fast.get("paused"),1);
    assert.equal(fast.get("chart"),1);
}
console.log("PASS.",gates.cpu.steps,"G16 instructions through",gates.cpu.fabric.net.gates.length,"NANDs each.");
