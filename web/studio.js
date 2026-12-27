"use strict";
class Studio {
    constructor(original,install,highlight) {
        const $=id=>document.getElementById(id), editor=$("draft");
        const toSource=files=>Object.fromEntries(Object.entries(files).map(([key,lines])=>[key,lines.join("\n")+"\n"]));
        const kit=window.FORGE;
        const projects={
            drift:{name:"Drift demo",entry:"drift.gl",sources:{"drift.gl":kit.examples["drift.gl"]},
                note:"Move with the arrows. Change speed on line 2 or try ship = 4 for a different craft."},
            game:{name:"Sundiver + Beacon",entry:"boot.gl",sources:toSource(original.sources),
                note:"The complete game and OS. Try changing lives in fleet.gl, or edit the title in sundiver.gl."},
            tiny:{name:"Tiny ship",entry:"hello.gl",sources:{"hello.gl":kit.examples["hello.gl"]},
                note:"A minimal sprite loop. Each PUT pair draws a sprite. SHOW presents a new frame."},
            blank:{name:"New program",entry:"main.gl",sources:{"main.gl":"proc main()\n  while 1\n    show()\n  end\nend\n"},
                note:"Start here for a blank cartridge. Use PUT for display words and SHOW to present the frame."},
            compiler:{name:"Forge compiler",entry:"forge.gl",sources:{...kit.sources},
                note:"Build this compiler, use the result to compile its own source again, then compare every output word."}
        };
        let project,file,latest=null;
        const select=$("project"),files=$("draftFile"),message=$("compilerMessage");
        for(const [key,p] of Object.entries(projects))select.add(new Option(p.name,key));
        function scroll() {
            $("lineNumbers").scrollTop=editor.scrollTop;
            $("syntax").scrollTop=editor.scrollTop;
            $("syntax").scrollLeft=editor.scrollLeft;
        }
        function position() {
            const v=editor.value.slice(0,editor.selectionStart).split("\n");
            $("cursor").textContent="Ln "+v.length+"   Col "+(v.at(-1).length+1);
        }
        function paint() {
            const lines=editor.value.split("\n");
            $("lineNumbers").textContent=lines.map((_,i)=>i+1).join("\n");
            $("syntax").innerHTML=lines.map(highlight).join("\n")+"\n";
            scroll();position();
        }
        function open(name) {
            files.value=file=name;
            editor.value=project.sources[name];
            editor.scrollTop=editor.scrollLeft=0;
            editor.setSelectionRange(0,0);
            paint();
        }
        function report(text,problem=false,result=null) {
            latest=result;
            $("saveRom").hidden=!result;
            message.classList.toggle("error",problem);
            message.textContent=text;
            $("compilerStats").replaceChildren();
            if(!result)return;
            const stats=result.stats;
            for(const [label,value] of [["ROM words",result.rom.length],["RAM words",result.used],
                    ["Instructions",stats.steps],["Build time",stats.elapsed+" ms"]]) {
                const row=document.createElement("div"),b=document.createElement("b");
                row.className="row";
                b.textContent=value.toLocaleString("en-US");
                row.append(label,b);$("compilerStats").append(row);
            }
        }
        function choose() {
            project=projects[select.value];
            $("projectNote").textContent=project.note;
            files.replaceChildren();
            for(const name of Object.keys(project.sources))files.add(new Option(name,name));
            $("buildCart").textContent=select.value==="compiler"?"Check compiler":"Build & play";
            open(project.entry);
            report("Ready to compile "+project.entry);
        }
        select.onchange=choose;files.onchange=()=>open(files.value);
        editor.oninput=()=>{
            project.sources[file]=editor.value;
            if(latest||message.classList.contains("error"))report("Edited · build to update the ROM");
            paint();
        };
        editor.onscroll=scroll;
        editor.onkeyup=editor.onclick=editor.onselect=position;
        editor.onkeydown=e=>{
            if((e.ctrlKey||e.metaKey)&&e.key==="Enter"){e.preventDefault();build();return;}
            if(e.key==="Tab"&&!e.shiftKey){
                e.preventDefault();editor.setRangeText("  ",editor.selectionStart,editor.selectionEnd,"end");
                editor.oninput();
            }
        };
        function save(name,text) {
            const a=document.createElement("a");
            const url=URL.createObjectURL(new Blob([text],{type:"text/plain"}));
            a.download=name;a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
        }
        $("saveText").onclick=()=>save(file,editor.value);
        $("saveRom").onclick=()=>{
            if(latest)save(project.entry.replace(/\.gl$/i,".hex"),latest.rom.map(w=>G16.hex(w).toLowerCase()+"\n").join(""));
        };
        $("openText").onclick=()=>$("localSource").click();
        $("localSource").onchange=async e=>{
            const list=Array.from(e.target.files);
            if(!list.length)return;
            try {
                if(list.length>31||list.some(f=>!f.name.toLowerCase().endsWith(".gl")||f.size>262144))
                    throw Error("Choose up to 31 small Glimmer .gl files");
                const sources=Object.fromEntries(await Promise.all(list.map(async f=>[f.name,await f.text()])));
                const entry=["boot.gl","main.gl","forge.gl"].find(n=>Object.hasOwn(sources,n))||list[0].name;
                const key="local"+select.length;
                projects[key]={entry,name:entry,sources,note:"Local project. The entry file is "+entry+"."};
                select.add(new Option(entry,key));select.value=key;choose();
            } catch(err) {report(err.message,true);}
            e.target.value="";
        };
        $("loadDefault").onclick=()=>install(original,"Sundiver");
        function build() {
            const button=$("buildCart");
            if(button.disabled)return;
            button.disabled=select.disabled=files.disabled=true;
            report("Running Forge on G16…");
            setTimeout(()=>{
                try {
                    const run=rom=>G16.compile(rom,window.FABRIC,project.sources,project.entry);
                    const result=run(kit.rom);
                    if(select.value==="compiler"||project.entry==="forge.gl") {
                        const second=run(result.rom);
                        const same=(a,b)=>a.length===b.length&&a.every((w,i)=>b[i]===w);
                        if(!same(result.rom,second.rom))throw Error("The two compiler generations differ.");
                        const seed=same(result.rom,kit.rom);
                        report(seed?"Verified · seed and both generations match byte for byte.":"Both generations match. This compiler differs from the original seed.",false,result);
                    } else {
                        report("Built "+project.entry+" successfully",false,result);
                        install(result,select.value==="game"?"Sundiver":project.name);
                    }
                } catch(err) {
                    report(err.message,true);
                    if(err.nameOfFile&&Object.hasOwn(project.sources,err.nameOfFile)){
                        open(err.nameOfFile);
                        const lines=editor.value.split("\n");
                        const line=Math.max(0,err.line-1);
                        const start=lines.slice(0,line).reduce((off,row)=>off+row.length+1,0);
                        editor.focus();editor.setSelectionRange(start,start+(lines[line]||"").length);
                        editor.scrollTop=Math.max(0,24*(line-4));scroll();position();
                    }
                } finally {button.disabled=select.disabled=files.disabled=false;}
            },32);
        }
        $("buildCart").onclick=build;
        choose();
    }
};
