// The decoder and bus are a separate diagnostic read of the memory.
// Sweep the whole address space, then visit every column and the wrap.
"use strict";
const assert=require("node:assert/strict");
require("../web/machine.js");
require("../web/probes.js");
const cart=require("../build/game.json"),net=require("../build/fabric.json");
const cpu=new G16.Computer(cart,net),scope=new G16.Probes(cpu,new G16.Display(cart.art),cart.art);
let total=0;
for(const [name,key] of Object.entries(scope.readers)){
    const column=scope.columns[key],hw=scope.blocks[scope.menu[name]],memory=cpu[key];
    const mask=memory.length-1;
    const pins=hw.net.inputs.address,lines=hw.net.names.row;
    if(key!=="rom"){
        for(let i=0;i<memory.length;i++)memory[i]=(i*33813+4103)&((1<<column.width)-1);
    } else {
        assert(hw.size>65536);
        assert(Math.max(...hw.parents.subarray(-20))>65535);
    }
    const original=memory.slice();
    // There are no direct reads of the selected row in the event queue.
    // Only change address pins after the full set of Q inputs is loaded.
    hw.sample(memory,mask,0,0);
    for(let row=0;row<memory.length;row++){
        const diff=(row-1)^row, toggles=[];
        if(row){
            for(let i=0;i<pins.length;i++)if((diff>>i)&1)toggles.push(pins[i]);
            hw.propagate(hw.values,toggles);
        }
        assert.equal(hw.values[lines[row]],1);
        assert.equal(hw.read("read_bit"),memory[row]&1);
        if(row)assert.equal(hw.values[lines[row-1]],0);
        total++;
    }
    for(let bit=0;bit<column.width;bit++){
        const to=bit===0?0:(bit*1777)&mask,from=to^mask;
        Object.assign(column,{from,to,bit});
        const t=scope.sample(name);
        assert.equal(hw.read("address",t.before),from);
        assert.equal(hw.read("address"),to);
        assert.equal(hw.read("read_bit",t.before),memory[from]>>>bit&1);
        assert.equal(hw.read("read_bit"),memory[to]>>>bit&1);
        assert.equal(hw.read("cell_bit"),hw.read("read_bit"));
        assert.equal(hw.read("term_n"),hw.read("cell_bit")^1);
        assert.equal(hw.read("word_line",t.before),0);
        assert.equal(hw.read("word_line"),1);
        assert(t.events.length>pins.length);
        assert.equal(lines.reduce((sum,id)=>sum+hw.values[id],0),1);
        const v=t.before.slice();
        for(const group of t.events)for(const w of group)v[w]^=1;
        assert.deepEqual(v,hw.values);
        assert.deepEqual(v,t.current);
    }
    assert.deepEqual(original,memory);
    assert.equal(hw.sample(memory,mask,mask,0).events.length,0);
    assert.throws(()=>hw.sample(memory,0,memory.length,0),RangeError);
    console.log(name,hw.net.gates.length,"NANDs",hw.size,"wires");
}
assert.equal(total,20544);
console.log("PASS all "+total+" row addresses, single enabled lines, every bit position and wrapped reads");
