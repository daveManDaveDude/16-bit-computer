/* Exercise error paths on the compiler built by the compiler. */
"use strict";
const assert=require("node:assert/strict");
require("../web/machine.js");
require("../web/drive.js");
const net=require("../build/fabric.json");
const compiler=require("../build/forge.stage2.json").rom;
const compile=(entry,others={},limit)=>G16.compile(compiler,net,{"main.gl":entry,...others},"main.gl",limit);
const program=body=>"proc main()\n"+body+"\nend\n";
const invalid=[
    ["out(1",9], ["missing()",28], ["out(x)",13], ["var a[4097]",19],
    ["break",34], ["out(0x10000)",8], ["out(65536)",8], ["out(0b123)",8],
    ["keys(0)",27], ["var nums[2]\nnums[2] = 0",14], ["var a,a",18],
    ["var a[2]\nout(a)",15], ['out("abc)',4], ['out("λ")',37],
    ["out("+("(".repeat(26))+"1"+")".repeat(26)+")",16],
    ["if 1\n  out(2)",20], ["var i\nfor i=1 to 10 step 0\nend",32],
    ["out("+"v".repeat(128)+")",1], ["if 0\n".repeat(32)+"end\n".repeat(32),31],
    ["var v[4096]\nout(v[0]*v[1])",19]
];
for(const [body,code] of invalid){
    assert.throws(()=>compile(program(body)),e=>e.diagnostic===code,body.slice(0,40));
}
assert.throws(()=>compile('include "lost.gl"\n'+program("")),/main.gl:1 .*Included file not found/);
assert.throws(()=>compile('include "bad.gl"\n'+program(""),{"bad.gl":"proc sub()\nout(oops)\nend"}),
    e=>e.diagnostic===13 && e.nameOfFile==="bad.gl" && e.line===2);
assert.throws(()=>compile('include "bad.gl" extra\n'+program("")),e=>e.diagnostic===9);
assert.throws(()=>compile(program(""),{},5),/instruction limit/);
assert.throws(()=>compile(program("\0")),/Invalid source page/);
assert.throws(()=>compile("a".repeat(65534)),/Invalid source page/);
const tiny=compile(program("out(42)"));
assert.deepEqual(tiny.rom,[0xc002,1,0x102a,34,7]);
assert.deepEqual(tiny.locations[2],["main.gl",2]);
console.log("PASS Forge: native diagnostics, source coordinates, disk limits and clean recovery");
