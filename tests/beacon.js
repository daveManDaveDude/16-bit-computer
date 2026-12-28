/* Drive the real Glimmer window manager. No direct writes to GUI state. */
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const root=path.resolve(__dirname,"..");
process.chdir(root);
require("../web/machine.js");
require("../web/beacon.js");
require("../web/screen.js");
const data=require("../build/beacon-os.json"),net=require("../build/fabric.json");
require("../web/volume.js");
const drive=(files=Object.entries(data.files),settings=0)=>({files,settings,save:()=>true});
const board=(volume=drive(),options={})=>new G16.Beacon(data,net,volume,options);
const controller=new G16.BeaconDisplay(data);
function checksum(pixels){
    let h=0;
    for(const v of pixels)h=(h<<1)^(h<0?0x04c11db7:0)^((v&255)<<16|(v&65280)|(v>>16&255));
    return (h>>>0).toString(16).padStart(8,"0");
}
function screenText(cells){
    return Array.from({length:40},(_,y)=>Array.from(cells.subarray(128*y,128*y+128),
        v=>(v&255)>=32&&(v&255)<127?String.fromCharCode(v&255):" ").join("")).join("\n");
}
let b;
const value=n=>b.value(n);
function expect(obj) {
    for(const [k,v] of Object.entries(obj))assert.equal(value(k),v,"expected "+k+" = "+v+", got "+value(k));
}
function start(volume=drive(),options={}){
    b=board(volume,options);
    controller.reset=true;
    b.clock=17*256+28;
    b.frame();b.frame();
}
function key(c){b.frame(undefined,undefined,0,c);}
function text(s){for(const c of s)key(c==="\n"?13:c.charCodeAt(0));}
function click(x,y,button=128){b.frame(x,y,button);b.frame(x,y);}
function drag(x,y,n,m){b.frame(x,y,128);b.frame(n,m,128);b.frame(n,m);}
function file(id){click(135,139+36*(id-1));}
function buffer(){
    const n=value("length"),p=value("caret");
    return Array.from({length:n},(_,i)=>String.fromCharCode(b.ram[0x30000+i+(i<p?0:8192-n)])).join("");
}
function lines(){
    const s=buffer(),p=value("caret"),rows=[0];
    for(let i=0;i<s.length;i++)if(s[i]==="\n")rows.push(i+1);
    expect({last:rows.length-1,row:s.slice(0,p).split("\n").length-1});
    rows.push(s.length+1);
    const base=data.symbols.lines[0];
    assert.deepEqual(Array.from(b.cpu.ram.subarray(base,base+rows.length)),rows);
    assert.ok(value("anchor")<=s.length&&p<=s.length);
}
function compile(run=false){
    key(run?12:18);
    assert.equal(value("task"),1);
    // The compiler might itself be building Beacon from eight source files.
    for(let i=0;!b.advance(150000);i++)assert.ok(i<500,"Forge timed out");
    assert.equal(b.mode,0);assert.equal(value("built"),1);
    if(run&&!value("diagnostic"))b.frame();
}
function enter(s){key(14);text(s);assert.equal(buffer(),s);}
function pixels(){return controller.render(b);}
function snap(name){
    const px=pixels();
    const image=Buffer.from(px.buffer,px.byteOffset,px.byteLength);
    fs.writeFileSync("build/beacon-"+name+".rgba",image);
    if(!b.gameVisible){
        const words=[b.settings,b.mx,b.my,...b.screen];
        const raw=Buffer.alloc(words.length*2);
        words.forEach((v,i)=>raw.writeUInt16BE(v,i*2));
        fs.writeFileSync("build/beacon-"+name+".cells",raw);
    }
    return checksum(px);
}
function fresh(){
    const ref=new G16.BeaconDisplay(data);
    assert.deepEqual(pixels(),ref.render(b),"stale cells or cursor damage");
}
function states(){
    const h={};
    start();
    expect({warm:1,mounted:1,current:1,changed:0,front:2,settings:0});
    assert.equal(buffer(),data.files["Flight.gl"]);
    assert.ok(screenText(b.screen).includes("Flight.gl"));
    assert.ok(b.lastCost<450000);
    h.normal=checksum(pixels());
    b.clock=65535;b.frame();
    assert.match(screenText(b.screen),/Flash/);
    assert.equal(checksum(pixels()),"8352994c","55D9 standalone HDMI 2 boot picture");
    b.clock=17*256+28;b.frame();
    b.frame(745,442);
    snap("desktop");
    for(const [x,y] of [[0,0],[1279,719],[0,719],[1279,0],[1105,341],[65535,65535]]){
        b.frame(x,y);fresh();
    }
    key(25);b.frame();h.large=checksum(pixels());
    expect({magnify:1});
    click(924,117);b.frame();h.double=checksum(pixels());
    expect({zoomed:1,visible_rows:15,visible_cols:59});
    b.frame(975,357);snap("large");
    click(1255,26);key(25);
    expect({zoomed:0,magnify:0});
    file(2);expect({current:2});
    compile(true);expect({front:3,words:5,result:2026,have_result:1,diagnostic:0,worked:1});
    assert.match(screenText(b.screen),/02026\s+07EA hex/);
    snap("forge");
    for(const [theme,name] of ["harbour","lagoon","copper"].entries()){
        click(594,680);click(597+theme*130,222);expect({settings:theme});
        drag(645,150,325,214);
        b.frame(1117,310);snap(name);fresh();
        drag(325,214,645,150);
    }
    const sounds=[];
    b.sound=id=>sounds.push(id);
    click(831,367);
    click(587,369);click(831,367);
    assert.deepEqual(sounds,[7]);
    click(580,298);click(571,334);click(816,335);
    expect({settings:62});
    b.frame(1273,713);fresh();snap("pointer");b.frame(324,291);fresh();
    click(575,453);expect({settings:0});
    click(859,449+8);key(27);
    click(727,673);
    expect({front:5,bank:65535});
    click(846,225);expect({bank:0});
    b.frame(919,305);snap("monitor");
    key(4);expect({address:8});key(3);
    key(1);expect({bank:63});text("fFFf");key(13);
    expect({address:65528,watch_address:65535,highlight:1});
    key(4);expect({address:0,highlight:0});key(5);expect({address:65472});
    key(6);expect({address:0});key(11);expect({address:65528});
    text("L");expect({bank:65535,address:0});
    text("1000");key(13);expect({address:0,entered:0,highlight:0});
    text("F0");key(8);key(27);expect({entered:0,front:5});
    text("faD");key(13);expect({address:4008,watch_address:4013,highlight:1});
    key(27);
    click(985,671);text("44*46+2=");expect({front:7,answer:2026});
    text("c7/0=");expect({zero_div:1});
    text("c8/2=");expect({answer:4,zero_div:0});
    key(20);expect({front:6});
    key(27);
    click(1027,459,32);expect({menu:4});
    click(1062,478);expect({front:2,menu:0});
    const x=data.symbols.xpos[0]+2,y=data.symbols.ypos[0]+2;
    drag(570,116,590,135);assert.equal(b.cpu.ram[x],30);assert.equal(b.cpu.ram[y],7);
    drag(957,588,1053,561);assert.ok(value("visible_cols")>58);
    start();click(142,7);expect({menu:1});
    click(164,25);expect({current:0,length:0});
    assert.equal(new Set(Object.values(h)).size,3);
    fs.writeFileSync("build/beacon-signatures.json",JSON.stringify(h));
    console.log("PASS window manager, tools, 720p, cursor clipping and themes",h);
}
function volumes(){
    const kv=new Map(),notices=[];
    const storage=()=>({
        getItem:key=>kv.get(key)??null,
        setItem:(key,value)=>kv.set(key,value)
    });
    const open=(name="")=>new G16.BeaconVolume(data.files,name,storage,t=>notices.push(t));
    const home=open(),lab=open("Lab"),stale=open("lab");
    assert.equal(lab.files.length,0);
    assert.throws(()=>open("a/b"));
    start(lab);
    const original=[["Main.gl","proc main()\r\n  out(2026)\rend\n"],["demo.txt","Hello!"]];
    assert.ok(lab.add(b,original));
    assert.equal(lab.files[0][1],"proc main()\n  out(2026)\nend\n");
    assert.equal(open("LAB").files.length,2);
    assert.equal(stale.save([["tmp.gl",""]]),false);
    assert.match(notices.pop(),/another tab/);
    assert.throws(()=>lab.add(b,[["DEMO.txt","New"]]),/already/);
    assert.throws(()=>lab.add(b,[["../BAD.gl",""]]));
    assert.throws(()=>lab.add(b,Array(7).fill(["hello.txt",""])),/Eight/);
    lab.preferences(29);assert.equal(open("Lab").settings,29);
    assert.equal(home.settings,0);
    assert.equal(home.files.length,4);
    start(open("lab"));
    compile(true);expect({result:2026,worked:1});
    key(14);text("Work in progress");
    assert.throws(()=>lab.add(b,[["new.txt",""]]),/Save/);
    assert.equal(buffer(),"Work in progress");
    kv.set(lab.key,JSON.stringify([["x.txt","a"],["X.txt","b"]]));
    const invalid=open("lab");
    assert.equal(invalid.files.length,0);
    assert.equal(invalid.save([["new.txt","hello"]]),false);
    assert.ok(kv.get(lab.key).includes("X.txt"));
    const blocked=new G16.BeaconVolume(data.files,"",()=>{throw Error("blocked");},t=>notices.push(t));
    assert.equal(blocked.save(blocked.files),false);
    assert.match(notices.pop(),/Ctrl\+Shift\+S/);
    console.log("PASS virtual discs, independent preferences, drop guards, storage faults, conflicts and import");
}
function documents(){
    start();
    key(16);key(24);expect({length:0,changed:1});
    key(26);assert.equal(buffer(),data.files["Flight.gl"]);expect({changed:0});
    key(21);expect({length:0});key(22);assert.equal(buffer(),data.files["Flight.gl"]);lines();
    key(14);expect({modal:1});key(27);expect({modal:0,changed:1});
    key(14);click(497,403);expect({length:0,modal:0});
    const sample="proc main()\n  out(41*50+5)\nend\n";
    text(sample);
    key(19);expect({modal:2});
    text("Sum");key(13);expect({modal:2});
    for(let i=0;i<3;i++)key(8);
    text("Chip");key(13);b.frame();
    expect({current:5,modal:0,changed:0});
    assert.deepEqual(b.drive.files.at(-1),["Chip.gl",sample]);
    file(1);file(5);assert.equal(buffer(),sample);
    compile(true);expect({result:2055,worked:1});
    click(209,666);key(35);expect({changed:1,build_ok:0,built:0,worked:0});
    b.drive.save=()=>false;
    key(19);b.frame();expect({modal:0,changed:1});
    assert.equal(b.drive.files[4][1],sample);
    key(26);expect({changed:0});
    key(14);text("proc main()\n  out(missing)\nend\n");compile();
    expect({front:3,diagnostic:13,bad_line:2,row:1});
    assert.match(screenText(b.screen),/Unknown variable/);
    click(210,670);
    key(16);text("proc main()\n  out(1)\nend\n");compile(true);
    expect({result:1,diagnostic:0});
    start(drive([["Tiny.txt","abcd\nef\nghij\n"]]));
    key(11);key(4);expect({caret:7});key(4);expect({caret:12});
    key(7);key(129);key(24);assert.equal(buffer(),"abcd\nefghij\n");lines();
    key(26);assert.equal(buffer(),"abcd\nef\nghij\n");lines();
    start(drive([["Full.txt","a".repeat(8159)]]));
    key(66);expect({length:8159,changed:0});key(11);key(8);key(9);
    expect({length:8158});key(26);expect({length:8159,changed:0});lines();
    key(16);key(24);expect({length:0});key(26);expect({length:8159,changed:0});lines();
    start(drive([["Rows.txt","\n".repeat(511)]]));
    key(13);expect({last:511,changed:0});key(16);key(35);
    expect({length:1,last:0});key(26);expect({last:511,changed:0});lines();
    start(drive([]));enter("ao");key(1);key(127);assert.equal(buffer(),"a");
    key(26);assert.equal(buffer(),"ao");key(16);key(9);assert.equal(buffer(),"  ");key(26);lines();
    console.log("PASS editing, file size and line boundaries, save conflicts and diagnostics");
}

function navigation(){
    const source="aaAab\nAaaab\nzz\nAaAAb aaAab";
    start(drive([["sample.txt",source]]));
    key(28);expect({modal:4});text("aaAab");key(13);
    expect({anchor:0,caret:5,row:0,changed:0});
    key(28);expect({anchor:6,caret:11,row:1});
    key(156);expect({anchor:0,caret:5});
    key(156);expect({anchor:source.length-5,caret:source.length,row:3});
    key(28);expect({anchor:0,caret:5});
    key(10);expect({modal:4,typed:5});text("zZ");key(13);
    expect({row:2,anchor:12,caret:14,changed:0});
    key(10);text("missing");key(13);expect({anchor:12,caret:14,changed:0});
    key(29);text("123");key(13);expect({modal:5});text("4");key(13);
    expect({row:3,caret:15,anchor:15,modal:0});
    click(225,6);click(247,136);expect({modal:4});
    text("AaAAb");key(13);
    expect({anchor:15,caret:20});
    text("*");assert.equal(buffer(),source.slice(0,15)+"*"+source.slice(20));
    key(26);lines();assert.equal(buffer(),source);
    start(drive([["Exact.txt","a".repeat(8158)+"b"]]));
    key(10);text("a".repeat(22)+"b");key(13);
    expect({anchor:8136,caret:8159,changed:0});lines();
    // A wheel event over a modal button must never accept an operation.
    key(14);text("x");key(19);text("Draft");
    click(484,402,1);expect({modal:2,changed:1});
    key(27);key(14);click(755,409,2);expect({modal:1,changed:1});key(27);
    console.log("PASS find, reverse, wrap, go to line, replacement, 8159-byte search and modal input");
}

function fuzz() {
    start(drive([["Text.txt",""]]));
    // A plain string and a history of snapshots are independent of the
    // two-bank edit representation, line index and movable gap.
    let seed=456789,s="",p=0,a=0,clipboard="",past=[],future=[];
    function random(n){
        seed=(Math.imul(1664525,seed)+1013904223)>>>0;
        return (seed>>>10)%n;
    }
    function change(lo,hi,insert){
        if(lo===hi&&!insert)return;
        past.push([s,hi,lo+insert.length]);
        if(past.length>16)past.shift();
        future=[];
        s=s.slice(0,lo)+insert+s.slice(hi);
        p=a=lo+insert.length;
    }
    const keys=[1,2,129,130,135,139,7,11,13,9,127,8,26,26,21,22,24,17,16,25];
    for(let i=0;i<1250;i++){
        let c=random(3)?keys[random(keys.length)]:32+random(95);
        const lo=Math.min(a,p),hi=Math.max(a,p);
        if(c===16){a=0;p=s.length;}
        else if(c===21||c===26){
            const [src,dest]=c===26?[past,future]:[future,past];
            if(src.length){
                const [restore,caret,reverse]=src.pop();
                dest.push([s,reverse,caret]);s=restore;p=a=caret;
            }else a=p;
        }else if(c===24||c===17){
            if(lo!==hi){
                clipboard=s.slice(lo,hi);
                if(c===24)change(lo,hi,"");
            }
        }else if(c===22){
            if(clipboard&&s.length+clipboard.length<8159)change(lo,hi,clipboard);
        }else if(c===127||c===8){
            if(lo!==hi)change(lo,hi,"");
            else if(c===8&&p)change(p-1,p,"");
            else if(c===127&&p<s.length)change(p,p+1,"");
        }else if(c===9||c===13||(c>=32&&c<=126)){
            change(lo,hi,c===9?"  ":c===13?"\n":String.fromCharCode(c));
        }else if(c!==25){
            const k=c&127;
            if(k===1)p=c===1&&lo!==hi?lo:Math.max(0,p-1);
            if(k===2)p=c===2&&lo!==hi?hi:Math.min(s.length,p+1);
            if(k===7)p=s.slice(0,p).lastIndexOf("\n")+1;
            if(k===11)p=s.indexOf("\n",p)<0?s.length:s.indexOf("\n",p);
            if(c<128)a=p;
        }
        key(c);
        try{
            assert.equal(buffer(),s);expect({caret:p,anchor:a});lines();
        }catch(e){throw Error("Edit "+i+" key "+c+", seed "+seed+"\n"+e.stack);}
    }
    console.log("PASS 1,250 mixed edits against plain strings");
}
function programs(){
    start();
    const simple=(body)=>"proc main()\n"+body+"\nend\n";
    enter(simple("  out(0x7e0f)\n  out(65535)\n  out(4321)\n  out(0x7e0f)\n  out(65535)\n  out(input()+input())"));
    compile(true);expect({result:4321,have_result:1,worked:1});
    assert.equal(b.ram[4194303],4321);
    // The previous session's high bank must be zero on the next launch,
    // even when launching the same compiled image without a fresh build.
    b.ram[0x300000]=123;
    b.enter(2);
    assert.equal(b.ram[0x300000],0);
    b.stop();
    start(drive([["main.gl",'include "double.gl"\n'+simple("  out(twice(1013))")],
                ["double.gl","proc twice(n)\n  return n+n\nend\n"]]));
    compile(true);expect({diagnostic:0,result:2026});
    start();
    const bufferOfLoop=simple("  while 1\n  end");
    enter(bufferOfLoop);
    key(12);b.frame();
    assert.equal(b.advance(80000),false);assert.equal(b.mode,2);
    assert.equal(b.editorValue('changed'),1);
    assert.equal(Buffer.from(b.document().bytes).toString(),bufferOfLoop);
    b.stop();b.frame();expect({interrupted:1,changed:1,front:2});
    key(18);assert.equal(b.advance(1000),false);
    while(b.mode===0)assert.equal(b.advance(1000),false);
    assert.equal(b.mode,1);b.stop();b.frame();expect({front:2,built:0,build_ok:0});
    start();
    compile(true);assert.equal(b.mode,2);assert.equal(b.cpu.front.length,2);
    const y=b.cpu.front[1];
    b.frame(undefined,undefined,1);assert.equal(b.cpu.front[1],y-1);
    for(let i=0;i<180;i++)b.frame(undefined,undefined,1);
    assert.equal(b.cpu.front[1],256);
    for(let i=0;i<180;i++)b.frame(undefined,undefined,2);
    assert.equal(b.cpu.front[1],420);
    b.stop();b.frame();expect({front:2,current:1});
    click(468,667);b.frame();assert.equal(b.mode,3);
    b.frame();snap("sundiver");fresh();
    b.frame(undefined,undefined,4);
    for(let i=0;i<15;i++)b.frame();
    assert.ok(b.cpu.front.length>80);
    b.stop();b.frame();assert.equal(b.mode,0);fresh();expect({current:1,front:2});
    start(drive(),{mount:false});assert.match(screenText(b.screen),/Waiting for the PC/);
    b.progress=38;b.frame();assert.match(screenText(b.screen),/Loading the desktop/);
    b.mount();b.frame();b.frame();
    expect({current:1,front:2,mounted:1});
    const source=["main.gl",...fs.readdirSync("desktop").filter(n=>n.endsWith(".gl")&&n!=="main.gl")];
    assert.equal(source.length,8);
    start(drive(source.map(n=>[n,fs.readFileSync("desktop/"+n,"ascii").replace(/\r/g,"")])));
    compile();expect({diagnostic:0,words:data.rom.length,variables:data.used});
    assert.deepEqual(Array.from(b.ram.slice(0x280000,0x280000+data.rom.length)),data.rom);
    console.log("PASS loader, guest RAM, includes, abort, game and native desktop rebuild:",data.rom.length,"words");
}
function compareEngines(){
    // Start before the loader has seen a mounted volume. The more
    // expensive timed simulation tests the first two complete boot frames.
    for(const engine of ["nand","timed"]){
        const guest=board(drive(),{mount:false,engine}),ref=board(drive(),{mount:false});
        for(let i=0;i<(engine==="timed"&&!process.argv.includes("--timed")?2:5);i++){
            if(i===2){ref.mount();guest.mount();}
            const args=i===3?[740,442,0,25]:i===4?[365,158,128]:[];
            ref.frame(...args);guest.frame(...args);
            assert.deepEqual(guest.screen,ref.screen);
            assert.deepEqual(guest.cpu.ram,ref.cpu.ram);
            assert.deepEqual(guest.ram,ref.ram);
            for(const name of ["pc","a","x","sp","rp","ticks","steps"])
                assert.equal(guest.cpu[name],ref.cpu[name],name);
        }
        console.log("PASS",engine,"vs ISA,",guest.total.toLocaleString("en-US"),"instructions");
    }
}
states();
if(!process.argv.includes('--screens')){volumes();documents();navigation();fuzz();programs();compareEngines();}
