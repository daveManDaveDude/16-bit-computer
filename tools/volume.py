"""Eight ASCII files in a user-owned directory. No command or path from a guest is executed."""
from dataclasses import dataclass
from pathlib import Path
import os
import re
import tempfile

from .desktop import examples

SLOT=8192
HEADER=32
MAX_TEXT=SLOT-HEADER-1
SLOTS=8


def check_name(name):
    if (not re.fullmatch(r"[a-zA-Z0-9_-]{1,19}\.(gl|txt)",name,re.I|re.ASCII) or
            re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]",name.split(".")[0],re.I|re.ASCII)):
        raise ValueError("Choose a simple .gl or .txt filename")


@dataclass(frozen=True)
class Document:
    name:str
    body:str

    def __post_init__(self):
        check_name(self.name)
        if (len(self.body)>MAX_TEXT or self.body.count("\n")>511 or
                re.search(r"[^\n -~]",self.body)):
            raise ValueError(f"{self.name} needs up to {MAX_TEXT} printable ASCII characters and 512 lines")

    def encode(self):
        return [len(self.body)+1,*self.name.encode('ascii'),*([0]*(HEADER-len(self.name)-1)),
                *self.body.encode('ascii'),0]

    @classmethod
    def decode(cls,words):
        if len(words)<HEADER or not 1<=words[0]<=MAX_TEXT+1 or len(words)<HEADER+words[0]:
            raise ValueError("Invalid Beacon file size")
        end=HEADER+words[0]-1
        if words[end] or 0 not in words[1:25]:
            raise ValueError("Unterminated file or file name")
        name=bytes(words[1:25]).split(b"\0",1)[0].decode("ascii")
        return cls(name,bytes(words[HEADER:end]).decode("ascii"))


def linked(path):
    return path.is_symlink() or getattr(path,"is_junction",lambda:False)() or (
        os.name=="nt" and path.exists() and bool(path.lstat().st_file_attributes&0x400))


class Volume:
    def __init__(self,folder):
        self.folder=Path(folder).absolute()
        if linked(self.folder):
            raise ValueError("Choose a directory, not a link")
        self.folder.mkdir(exist_ok=True)
        self.documents=[]
        self.original={}
        defaults=examples()
        if not any(self.folder.iterdir()):
            for name,body in defaults.items():
                with (self.folder/name).open('xb') as f:
                    f.write(body.encode('ascii'))
        order=list(defaults)
        files=sorted(self.folder.iterdir(),key=lambda p:(
            order.index(p.name) if p.name in order else len(order),p.name.lower()))
        for file in files:
            if file.suffix.lower() not in (".gl",".txt"):
                continue
            if linked(file) or not file.is_file() or file.stat().st_size>MAX_TEXT+512:
                raise ValueError(f"Unsupported document {file.name} in {self.folder}")
            name=file.name
            check_name(name)
            if name.lower() in self.original or len(self.documents)>=SLOTS:
                raise ValueError("Use at most eight documents, each with a distinct name")
            raw=file.read_bytes()
            body=raw.decode("ascii").replace("\r\n","\n").replace("\r","\n")
            self.documents.append(Document(name,body))
            self.original[name.lower()]=raw
        self.pref_file=self.folder/".beacon-prefs"
        self.settings=0
        if (not linked(self.pref_file) and self.pref_file.is_file() and
                self.pref_file.stat().st_size<=3):
            value=self.pref_file.read_bytes()
            if value.isdigit() and int(value)<64 and int(value)&3!=3:
                self.settings=int(value)

    def _publish(self,file,data,replace):
        if linked(self.folder) or linked(file):
            raise OSError("Refusing to save through a link")
        with tempfile.NamedTemporaryFile(dir=self.folder,delete=False) as tmp:
            path=Path(tmp.name)
            try:
                tmp.write(data)
                tmp.flush()
                os.fsync(tmp.fileno())
            except BaseException:
                tmp.close()
                path.unlink(missing_ok=True)
                raise
        try:
            if replace:
                if file!=self.pref_file:
                    prev=self.original[file.name.lower()]
                    if file.stat().st_size!=len(prev) or file.read_bytes()!=prev:
                        raise OSError("Document changed on PC since mount. Choose Save as.")
                path.replace(file)
            elif os.name=="nt":
                # MoveFile on Windows refuses to overwrite a destination.
                # This also works on drives without hard-link support.
                path.rename(file)
            else:
                # On POSIX rename overwrites. Bind a fresh name atomically.
                os.link(path,file)
        finally:
            path.unlink(missing_ok=True)

    def save(self,index,doc):
        if not 0<=index<SLOTS or index>len(self.documents):
            raise ValueError("Invalid Beacon slot")
        new=index==len(self.documents)
        if (new and doc.name.lower() in self.original) or (
                not new and doc.name!=self.documents[index].name):
            raise ValueError("File name or slot changed. Reconnect the desktop.")
        data=doc.body.encode('ascii')
        self._publish(self.folder/doc.name,data,not new)
        self.original[doc.name.lower()]=data
        if new:
            self.documents.append(doc)
        else:
            self.documents[index]=doc

    def preferences(self,options):
        if not 0<=options<64 or options&3==3:
            raise ValueError("Unknown control panel settings")
        if self.settings!=options:
            self._publish(self.pref_file,str(options).encode('ascii'),self.pref_file.exists())
            self.settings=options
