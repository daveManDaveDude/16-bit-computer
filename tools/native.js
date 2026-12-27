/* Run a Glimmer-compiled Forge ROM, with a host directory mounted as text. */
"use strict";
const path=require("node:path"),fs=require("node:fs");
require("../web/machine.js");
require("../web/drive.js");
const net=require("../build/fabric.json");
const readHex=file=>fs.readFileSync(file,"utf8").trim().split(/\s+/).map(w=>parseInt(w,16));
function writeHex(file,words){
    fs.writeFileSync(file,Array.from(words,w=>w.toString(16).padStart(4,"0")+"\n").join(""));
}
function compile(rom,source) {
    const folder=path.dirname(source),entry=path.basename(source);
    const names=fs.readdirSync(folder).filter(f=>f.endsWith(".gl"));
    const sources=Object.fromEntries(names.map(f=>[f,fs.readFileSync(path.join(folder,f),"utf8")]));
    const result=G16.compile(rom,net,sources,entry);
    const {tokens,steps,elapsed,dataMax,linkMax}=result.stats;
    console.log(entry+": "+tokens+" tokens, "+result.rom.length+" words, "+result.used+
        " RAM, "+steps.toLocaleString("en-US")+" steps, peak stacks "+dataMax+"/"+linkMax+
        " ("+elapsed+" ms)");
    return result;
}
if(require.main===module) {
    const [binary,entry,out,metadata]=process.argv.slice(2);
    if(!out)throw Error("Usage: node tools/native.js compiler.hex entry.gl output.hex [metadata.json]");
    const result=compile(readHex(binary),entry);
    writeHex(out,result.rom);
    if(metadata)fs.writeFileSync(metadata,JSON.stringify(result));
}
module.exports={compile,readHex,writeHex};
