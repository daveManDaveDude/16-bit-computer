"use strict";
// The compiler is a G16 ROM. This adapter serves words over the machine's
// two existing data ports and decodes its published symbol and line tables.
(() => {
const errors=[
    "","Name or string exceeds 127 characters","Name table is full","Source page overflow",
    "Unterminated string","Expected a file name","Included file not found","Too many tokens",
    "Integer literal is invalid or exceeds 65535","Unexpected token or missing punctuation",
    "Expected an identifier","Expression too long","Unknown operator","Unknown variable",
    "Index out of range","Array requires an index","Expression too deep","Expected a constant",
    "Duplicate symbol","Out of work RAM","Missing end","Duplicate or reserved procedure",
    "Too many procedures","Expected const, var or proc","Expected proc main()",
    "Cartridge exceeds 16384 words","Recursive frame exceeds 32 words","Argument count mismatch",
    "Unknown procedure","Unknown expression","Branch too far","Too many nested blocks",
    "Invalid for step","Unexpected else","Loop control outside a loop","Expected a procedure call",
    "Non-ASCII token","Strings use one-byte characters"
];
class Drive {
    constructor(sources,entry) {
        if(!Object.hasOwn(sources,entry))throw Error("Missing entry "+entry);
        this.files=["",entry,...Object.keys(sources).filter(name=>name!==entry).sort()];
        if(this.files.length>32)throw Error("At most 31 mounted source pages");
        this.pages=Array(256);
        this.phase=0;
        this.page(0)[0]=this.files.length-1;
        for(let i=1;i<this.files.length;i++){
            const name=this.files[i];
            const text=sources[name].replace(/\r\n?/g,"\n");
            if(name.length>=128||text.length>=65534||text.includes("\0"))throw Error("Invalid source page "+name);
            this.page(0).set(Array.from(name,c=>c.charCodeAt(0)),i*128);
            this.page(i).set(Array.from(text,c=>c.charCodeAt(0)));
        }
    }
    page(i) {return this.pages[i]??=new Uint16Array(65536);}
    out(value) {
        if(this.phase===0) {
            if(value>255)throw Error("Page out of bounds: "+value);
            this.bank=value;
            this.phase=1;
        } else if(this.phase===1) {
            this.address=value;
            this.phase=2;
        } else {
            if(this.bank<32)throw Error("Write to a read-only source page");
            this.page(this.bank)[this.address]=value;
            this.phase=0;
        }
    }
    input() {
        if(this.phase!==2)throw Error("Missing disk address");
        this.phase=0;
        return this.page(this.bank)[this.address];
    }
}
function compile(compiler,net,sources,entry,limit=100000000) {
    const disk=new Drive(sources,entry),m=new G16.Computer({rom:compiler},net);
    const start=performance.now();
    let sp=0,rp=0,dataMax=0,linkMax=0;
    while(!m.halted) {
        const ir=m.rom[m.pc];
        if(ir===33)m.aux=disk.input();
        if(ir===34)disk.out(m.a);
        if(ir===3)sp++;
        if(ir===4||ir>=16&&ir<=31)sp--;
        if(ir>=49152)rp++;
        if(ir===7)rp--;
        if(sp>32||rp>32||sp<0||rp<0)throw Error("Stack error at "+G16.hex(m.pc)+" SP "+sp+" RP "+rp);
        dataMax=Math.max(dataMax,sp);linkMax=Math.max(linkMax,rp);
        m.step();
        if(m.steps>limit)throw Error("Compiler instruction limit at "+G16.hex(m.pc));
    }
    const [length,ram,error,file,line,tokens,tok,index]=disk.page(255);
    if(error){
        const name=disk.files[file]||entry;
        const err=Error(name+":"+line+" · "+(errors[error]||("Forge error "+error)));
        Object.assign(err,{diagnostic:error,nameOfFile:name,line,tok,index});
        throw err;
    }
    if(!length||length>16384||disk.phase||sp||rp)throw Error("Incomplete compiler output");
    const elapsed=Math.round(performance.now()-start);
    const [, , , , , , , ,dataStart,symbolCount]=disk.page(255);
    const symbols=Object.create(null),locations=Object.create(null);
    const string=id=>{
        let address=disk.page(34)[id],result="";
        const chars=disk.page(32);
        while(chars[address])result+=String.fromCharCode(chars[address++]);
        return result;
    };
    for(let i=0;i<symbolCount;i++) {
        const id=disk.page(204)[i],owner=disk.page(205)[i];
        symbols[(owner?string(owner)+".":"")+string(id)]=[disk.page(206)[i],disk.page(207)[i]];
    }
    for(let i=0;i<dataStart;i++) {
        const f=disk.page(202)[i];
        if(f)locations[i]=[disk.files[f],disk.page(203)[i]];
    }
    const rom=Array.from(disk.page(200).slice(0,length));
    const listing=Object.fromEntries(Object.entries(sources).map(([name,src])=>[name,src.split(/\r?\n/)]));
    return {rom,used:ram,symbols,locations,sources:listing,dataStart,
            stats:{tokens,steps:m.steps,elapsed,dataMax,linkMax}};
}
G16.compile=compile;
})();
