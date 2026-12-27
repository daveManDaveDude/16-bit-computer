"use strict";
// A named volume belongs to this browser profile. No PC files are opened
// until the user drops them on the display. Save only changes this copy.
G16.BeaconVolume=class BeaconVolume {
    constructor(files,label,storage,tell){
        if(!/^[a-z0-9_-]{0,32}$/i.test(label))throw Error("Choose a short disc name");
        this.key="genesis16.beacon2.disc"+(label?":"+label.toLowerCase():"");
        this.prefs=this.key+".prefs";
        this.storage=storage;
        this.tell=tell;
        this.settings=0;
        this.files=label?[]:Object.entries(files);
        try{
            const stored=storage().getItem(this.key);
            if(stored!==null){
                const list=JSON.parse(stored);
                this.check(list);
                this.files=list;
            }
            this.mounted=stored;
            const flags=Number(storage().getItem(this.prefs));
            if(Number.isInteger(flags)&&flags>=0&&flags<64&&(flags&3)!==3)this.settings=flags;
        }catch{
            this.tell("Local disc unavailable. Ctrl+Shift+S exports the editor buffer.");
        }
    }
    check(list){
        if(!Array.isArray(list)||list.length>8)
            throw Error("Eight files fit. Open Beacon.html#project for a new disc.");
        const names=new Set();
        for(const pair of list){
            if(!Array.isArray(pair)||pair.length!==2||!pair.every(x=>typeof x==="string")||
                    !G16.validDocument(...pair))
                throw Error("Use short .gl or .txt names and up to 8,159 printable ASCII characters.");
            const name=pair[0].toLowerCase();
            if(names.has(name))throw Error("Name already on disc. Rename the copy before adding it.");
            names.add(name);
        }
    }
    save(next){
        this.check(next);
        try{
            const storage=this.storage();
            if(storage.getItem(this.key)!==this.mounted){
                this.tell("Disc changed in another tab. Export with Ctrl+Shift+S before reloading.");
                return false;
            }
            const encoded=JSON.stringify(next);
            storage.setItem(this.key,encoded);
            this.mounted=encoded;
            this.files=next;
            return true;
        }catch{
            this.tell("Storage unavailable. Ctrl+Shift+S exports your text to a file.");
            return false;
        }
    }
    add(machine,files){
        if(!files.length)throw Error("Drop one or more .gl or .txt files here.");
        if(machine.mode||machine.value("task")||machine.value("modal"))
            throw Error("Return to the desktop and finish any open dialogue before adding files.");
        if(machine.editorValue("changed"))
            throw Error("Save the editor before adding files. Dropping files restarts the simulator.");
        const next=files.map(([name,text])=>[name,text.replace(/\r\n?/g,"\n")]).concat(this.files);
        return this.save(next);
    }
    preferences(flags){
        if(this.settings===flags)return;
        this.settings=flags;
        try{this.storage().setItem(this.prefs,String(flags));}catch{}
    }
};
