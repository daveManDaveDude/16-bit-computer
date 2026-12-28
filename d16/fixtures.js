// Both renderers use the same independent CPU and ray oracle. Keep
// their local reference data separate even when both tests are running.
"use strict";
const path=require("node:path"),fs=require("node:fs"),standalone=require("./machine");
const resident=process.argv.includes("--resident");
const dest=path.resolve(__dirname,resident?"../build/dock":"../build/d16");
const game=resident?new D16Game(require(dest+"/game.json"),require("../build/fabric.json"),
                               fs.readFileSync(dest+"/logical.bin"),null,true):standalone();
module.exports={game,dest,resident};
