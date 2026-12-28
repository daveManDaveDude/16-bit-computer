"use strict";
const fs=require("fs"),game=require("./machine")(),g=game.gpu,path=require("path");
let lines=[],tests=0,checks=0,seed=123;
const rand=()=> (seed=seed*16807%2147483647);
function run(type,rx,ry){
    const r=g.r, n=type===1?r[1]:r[1]+r[2];
    let count=0;
    if(type===2)g.cull();
    else count=g.ray(r[4],r[5],rx,ry,type===1);
    lines.push([type,n,r[4],r[5],rx,ry,count,g.count].join(" "));
    for(let j=0;j<count;j++){
        lines.push([g.ids[j],g.depth[j],g.u[j]].join(" "));
        checks++;
    }
    tests++;
}
for(let m=1;m<=9;m++){
    game.run(0,0,m,false);
    g.load(true);
    const r=g.r,base=m<<16;
    lines.push([3,r[1]+r[2],0,0,0,0,0,0].join(" "));
    for(let i=0;i<r[1]+r[2];i++){
        const p=i<r[1]?base+256+16*i:0xa0000+16*(i-r[1]);
        let v="";
        for(let j=3;j>=0;j--)v+=(g.mem[p+j]&(i>=r[1]&&!j?32767:65535)).toString(16).padStart(4,"0");
        lines.push(v);
    }
    run(2,r[7],r[8]);
    for(let i=0;i<12;i++)run(0,r[7]+(r[8]*(i-6)>>3),r[8]-(r[7]*(i-6)>>3));
    for(let i=0;i<8;i++)run(1,rand()%8000-4000,rand()%8000-4000);
}
fs.writeFileSync(path.join(__dirname,"../build/d16/rays.txt"),lines.join("\n")+"\n");
console.log(tests,"rays and culls,",checks,"ordered intersections");
