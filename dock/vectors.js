// Independent G16 execution of each resident ROM, before and after the
// hardware hand-off. All images and cartridge data remain in build/dock.
"use strict";
const fs=require("node:fs");
require("../web/machine.js");
require("../web/beacon.js");
require("../web/screen.js");
require("../d16/machine.js");
const path="build/dock/";
const input=name=>JSON.parse(fs.readFileSync(path+name+".json"));
const fabric=require("../build/fabric.json");
const data={...require("../build/beacon-os.json"),...input("beacon")};
data.art.icons.push(...JSON.parse(fs.readFileSync(path+"emblem.json")));
const b=new G16.Beacon(data,fabric);
const display=new G16.BeaconDisplay(data);
const table=[];
function write(name,pixels) {
    const buf=Buffer.from(pixels.buffer);
    fs.writeFileSync(path+name+".rgba",buf);
    let hash=0;
    for(const v of pixels)hash=(((hash<<1)^((hash<0)?0x04c11db7:0))^
                           ((v&255)<<16|(v&0xff00)|(v>>>16&255)))|0;
    return hash>>>0;
}
b.frame(); b.frame();
const desktop=write("desktop",display.render(b));
function newGame(){
    return new D16Game(input("game"),fabric,fs.readFileSync(path+"logical.bin"),null,true);
}
const {signature,screen}=require("./frame");
// Predict the full 720p scan independently from the indexed game picture.
// The idle opening animates, so allow every distinct frame in six seconds.
const idle=newGame(), opening={};
for(let i=0;i<120;i++){
    idle.run(0,0,0,true,0);
    const id=signature(idle.gpu);
    if(id in opening)continue;
    opening[id]=screen(idle.gpu);
}
fs.writeFileSync(path+"opening.json",JSON.stringify(opening));
const game=newGame(),g=game.gpu;
for(const [keys,delta=0,warp=0,command=0] of [[0],[64,12],[1,14],[0],[0,0,0,1],[8192],
        [0,0,0,2],[4096],[0],[1],[0]]){
    game.run(keys,delta,warp,true,command);
    const name="f"+table.length;
    write(name,g.rgb);
    fs.writeFileSync(path+name+".ram",Buffer.from(game.cpu.ram.buffer));
    table.push([keys,delta,warp,command,signature(g)]);
}
fs.writeFileSync(path+"test.txt",[desktop, data.symbols.changed[0],data.symbols.length[0],
    data.symbols.reboot[0],data.symbols.result[0],table.length,...table.flat()].join(" "));
console.log("Desktop",desktop.toString(16),"D16",table.map(a=>a[4].toString(16)).join(" "));
