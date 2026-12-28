"""Convert a local Episode 1 IWAD into the G16 cartridge's little-endian SDRAM banks.

No external programs, downloaded files, rendered views or PC-side game state.
All offsets in Bank are 16-bit word offsets. Bulk art addresses are bytes.
"""
from hashlib import sha256
from pathlib import Path
import math
import os
import struct

from tools.fpga import BUILD, ROOT

WORK = BUILD/"d16"
DIGEST = "1d7d43be501e67d927e415e0b8f3e29c3bf33075e859721816f652a526cac771"
TRANSPARENT = 255
WALLS = 0x200000
FLATS = 0x180000
PICTURES = 0x380000
SOUNDS = 0x540000
LINES = 0x100
SECTORS = 0x5800
THINGS = 0x6000
ACTIONS = 0x7000
KINDS = (
    (3004,"POSSA1",20), (9,"SPOSA1",30), (3001,"TROOA1",60),
    (3002,"SARGA1",150), (58,"SARGA1",150), (3003,"BOSSA1",1000),
    (2035,"BAR1A0",20), (2007,"CLIPA0",0), (2048,"AMMOA0",0),
    (2008,"SHELA0",0), (2049,"SBOXA0",0), (2010,"ROCKA0",0),
    (2046,"BROKA0",0), (2011,"STIMA0",0), (2012,"MEDIA0",0),
    (2014,"BON1A0",0), (2015,"BON2A0",0), (2018,"ARM1A0",0),
    (2019,"ARM2A0",0), (2013,"SOULA0",0), (2001,"SHOTA0",0),
    (2002,"MGUNA0",0), (2003,"LAUNA0",0), (2005,"CSAWA0",0),
    (5,"BKEYA0",0), (13,"RKEYA0",0), (6,"YKEYA0",0), (8,"BPAKA0",0),
    (2025,"SUITA0",0), (2024,"PVISA0",0), (2045,"PVISA0",0), (2026,"PMAPA0",0),
    (2028,"COLUA0",0), (48,"ELECA0",0), (35,"CBRAA0",0), (46,"TREDA0",0),
    (34,"CANDA0",0), (24,"POL5A0",0), (10,"PLAYW0",0), (12,"PLAYN0",0),
    (15,"PLAYN0",0),
)
# The port assigns these numbers to the G16's SFX instruction.
SAMPLES = ("PISTOL SHOTGN SGCOCK RLAUNC RXPLOD SAWFUL PUNCH ITEMUP WPNUP GETPOW "
           "PLPAIN PLDETH DOROPN DORCLS SWTCHN PSTART PSTOP TELEPT POSIT1 "
           "PODTH1 BGDTH1 SGTDTH BRSDTH FIRSHT FIRXPL CLAW BAREXP NOWAY "
           "BGSIT1 SGTSIT BRSSIT DMPAIN OOF SAWIDL").split()


def locate(path=None):
    folders = [ROOT, ROOT.parent/"inference_doom"/"third_party"/"doom_shareware",
               ROOT.parent/"inference_doom"/"build"/"third_party"/"doom_shareware"]
    if os.environ.get("DOOMWADDIR"):
        folders.insert(0,Path(os.environ["DOOMWADDIR"]))
    candidates = ([Path(path)] if path else
                  [folder/f for folder in folders for f in ("doom1.wad","DOOM1.WAD")])
    for f in candidates:
        if f.is_file():
            return f
    raise FileNotFoundError("Select the shareware 1.9 DOOM1.WAD or set DOOMWADDIR to its folder.")


def name(raw):
    return raw.split(b"\0",1)[0].decode("ascii").upper()


class Wad:
    def __init__(self,path=None):
        data=locate(path).read_bytes()
        if sha256(data).hexdigest()!=DIGEST:
            raise ValueError("Expected the Episode 1 shareware 1.9 IWAD. Other versions have different maps.")
        _,count,offset=struct.unpack_from("<4sII",data)
        self.entries=[(name(key),data[pos:pos+n]) for pos,n,key in
                      struct.iter_unpack("<II8s",data[offset:offset+16*count])]
        self.lumps=dict(self.entries)
        self.decoded={}
        p=self.lumps["PLAYPAL"][:768]
        self.palette=list(struct.iter_unpack("BBB",p))
        self.opaque=min(range(255),key=lambda i:math.dist(self.palette[i],self.palette[255]))

    def patch(self,key):
        if key not in self.decoded:
            b=self.lumps[key]
            w,h,left,top=struct.unpack_from("<hhhh",b)
            cols=[]
            for addr, in struct.iter_unpack("<I",b[8:8+4*w]):
                col=bytearray([TRANSPARENT])*h
                while b[addr]!=255:
                    y,n=b[addr:addr+2]
                    col[y:y+n]=b[addr+3:addr+3+n].replace(b"\xff",bytes([self.opaque]))
                    addr+=4+n
                assert len(col)==h
                cols.append(col)
            self.decoded[key]=(w,h,left,top,cols)
        return self.decoded[key]


class Bank:
    def __init__(self,ram,index):
        self.ram=ram
        self.base=index*0x20000

    def put(self,index,*values):
        if not 0<=index<=65536-len(values):
            raise ValueError(f"Bank overflow at {index}")
        struct.pack_into("<"+"H"*len(values),self.ram,self.base+index*2,
                         *(x&65535 for x in values))


class Media:
    def __init__(self,path=None):
        self.ram=bytearray(0x800000)
        self.bank=Bank(self.ram,0)
        self.wad=Wad(path)
        self.tex={"-":0}
        self.flats={"F_SKY1":0}
        self.pics={}
        self.ptr=PICTURES
        self.maps=[]
        self.bank.put(0,0xd016,1)
        self.bank.put(0x400,*(round(8192*math.sin(i*math.tau/1024)) for i in range(1024)))
        for i,(r,g,b) in enumerate(self.wad.palette):
            self.bank.put(0xc00+i*2,g*256+b,r)
        for i in range(16):
            cmap=self.wad.lumps["COLORMAP"]
            self.ram[0x2000+i*256:0x2100+i*256]=cmap[i*512:i*512+256]
        self.textures()
        self.pictures()
        self.instruments()
        self.audio()
        for i in range(1,10):
            self.maps.append(Level(self,i))
        for k,v in self.tex.items():
            if k.startswith("SW1"):
                self.bank.put(0x4700+v,self.tex.get("SW2"+k[3:],0))
        # Animation frames are always in consecutive slots.
        assert self.flats["NUKAGE1"]+2==self.flats["NUKAGE3"]

    def textures(self):
        source=self.wad.lumps
        patches=[name(p) for p, in struct.iter_unpack("<8s",source["PNAMES"][4:])]
        spec=source["TEXTURE1"]
        defs={}
        for start, in struct.iter_unpack("<I",spec[4:4+4*int.from_bytes(spec[:4],"little")]):
            key,w,h,n=struct.unpack_from("<8s4xHH4xH",spec,start)
            defs[name(key)]=(w,h,list(struct.iter_unpack("<hhH4x",spec[start+22:start+22+n*10])))
        cursor=0
        for key in sorted(defs,key=lambda k:(k!="SKY1",k)):
            w,h,parts=defs[key]
            width=1<<(w.bit_length()-1)
            columns=[bytearray([255])*128 for _ in range(width)]
            for dx,dy,num in parts:
                art=self.wad.patch(patches[num])[4]
                for i,col in enumerate(art):
                    if not 0<=i+dx<width:
                        continue
                    dst=columns[i+dx]
                    for j,c in enumerate(col):
                        if c!=255 and 0<=dy+j<128:
                            dst[dy+j]=c
            k=len(self.tex)
            self.tex[key]=k
            self.bank.put(0x800+2*k,cursor,width-1+(h<<8))
            start=WALLS+cursor*128
            cursor+=width
            assert WALLS+cursor*128<=PICTURES and k<256
            self.ram[start:WALLS+cursor*128]=b"".join(columns)
        self.wall_bytes=cursor*128
        # Some maps refer to the third frame even on the opening tic.
        for key in ("NUKAGE1","NUKAGE2","NUKAGE3"):
            self.flat(key)

    def flat(self,key):
        if key not in self.flats:
            slot=len(self.flats)
            self.flats[key]=slot
            off=FLATS+slot*4096
            pixels=self.wad.lumps[key]
            assert len(pixels)==4096 and off+4096<=WALLS
            self.ram[off:off+4096]=pixels
        return self.flats[key]

    def add_picture(self,key,w,h,left,top,pixels):
        if key in self.pics:
            return self.pics[key]
        n=len(self.pics)+1
        assert len(pixels)==w*h and self.ptr+w*h<=SOUNDS and n<1280
        self.bank.put(0x1800+8*n,w,h,left,top,self.ptr,self.ptr>>16)
        self.ram[self.ptr:self.ptr+w*h]=pixels
        self.ptr=(self.ptr+w*h+3)&~3
        self.pics[key]=n
        return n

    def pictures(self):
        aliases={}
        in_sprites=False
        for key,b in self.wad.entries:
            if key=="S_START": in_sprites=True
            if key=="S_END": in_sprites=False
            if not b:
                continue
            if in_sprites or key.startswith(("STT","STY","STG","STF","STK","STCFN","STBAR","STARMS",
                                            "WILV","WIF","WIMINUS","WIPC","WINUM","WIS")) or key in (
                    "M_PAUSE","M_DOOM","M_SKULL1","M_SKULL2","M_NGAME","M_EXIT","M_ENDGAM",
                    "M_HURT","M_JKILL","M_ULTRA","TITLEPIC","WIMAP0","CREDIT","HELP1","HELP2"):
                w,h,x,y,cols=self.wad.patch(key)
                pic=self.add_picture(key,w,h,x,y,b"".join(cols))
                if in_sprites:
                    aliases[key[:6]]=pic
                    if len(key)==8:
                        aliases[key[:4]+key[6:]]=pic|0x8000
        self.pics.update(aliases)
        for kind,(_,picture,health) in enumerate(KINDS,1):
            self.bank.put(0x4400+kind,self.pics[picture])
        # Each monster has a table of eight viewing directions for each pose.
        for kind,head in enumerate(("POSS","SPOS","TROO","SARG","SARG","BOSS"),1):
            for j in range(16):
                p=head+chr(65+j)
                for k in range(8):
                    pic=self.pics.get(p+str(k+1),self.pics.get(p+"0",0))
                    self.bank.put(0x4000+kind*128+j*8+k,pic)
        for i in range(128):
            self.bank.put(0x4500+i,self.pics.get(f"STCFN{i:03}",0))
        for v in range(256):
            self.bank.put(0x4600+v,round(math.atan(v/256)*1024/math.tau))

    def audio(self):
        self.samples={}
        addr=SOUNDS
        for i,key in enumerate(SAMPLES,1):
            b=self.wad.lumps["DS"+key]
            fmt,hz,n=struct.unpack_from("<HHI",b)
            assert fmt==3 and hz in (11025,22050)
            pcm=b[24:8+n-16:hz//11025]
            assert 0<len(pcm)<65536
            self.bank.put(0x6000+4*i,addr,addr>>16,len(pcm),0)
            self.ram[addr:addr+len(pcm)]=pcm
            self.samples[key]=i
            addr=(addr+len(pcm)+3)&~3
        assert addr<0x700000
        self.last=addr

    def instruments(self):
        # Map marker and menu plates in the same column format as the patches.
        for k in range(16):
            p=bytearray([255])*121
            a=k*math.tau/16
            def turn(x,y):
                return (5+round(math.cos(a)*x+math.sin(a)*y),
                        5+round(-math.sin(a)*x+math.cos(a)*y))
            for start,end in (((5,0),(-4,-3)),((5,0),(-4,3)),((-4,-3),(-2,0)),
                              ((-2,0),(-4,3)),((-2,0),(5,0))):
                stroke(p,11,turn(*start),turn(*end),4)
            self.add_picture(f"ARROW{k}",11,11,5,5,p)
        for name,w,h in (("PLATE",252,116),("BAND",320,14),("STRIP",212,28)):
            data=bytearray([5])*(w*h)
            for x in range(w):
                data[x*h]=100
                data[x*h+h-1]=44
            self.add_picture(name,w,h,0,0,data)
        self.add_picture("DOT",3,3,0,0,bytes([112])*9)

    def write(self):
        WORK.mkdir(parents=True,exist_ok=True)
        (WORK/"media.bin").write_bytes(self.ram[:self.last])
        print(f"Local IWAD verified. {len(self.maps)} maps, {len(self.tex)-1} wall textures, "
              f"{len(self.flats)-1} flats, {len(self.samples)} PCM effects.")
        print(f"SDRAM {self.last:,} bytes before sparse packing, {sum(len(m.lines) for m in self.maps):,} linedefs.")


def stroke(p,h,start,end,pen):
    x,y=start
    dx,dy=end[0]-x,end[1]-y
    n=max(abs(dx),abs(dy),1)
    for i in range(n+1):
        p[(x+round(i*dx/n))*h+y+round(i*dy/n)]=pen


MANUAL={1,26,27,28,31,32,33,34}
WALK={2,5,8,16,22,35,36,76,82,86,88,90,91,97,98}
PRESS={7,9,11,18,20,23,51,62,63,70,103}
KEYS={26:1,27:4,28:2,32:1,33:2,34:4}


class Level:
    def __init__(self,media,index):
        self.number=index
        self.bank=Bank(media.ram,index)
        self.media=media
        lumps=media.wad.entries
        start=next(n for n,(k,_) in enumerate(lumps) if k==f"E1M{index}")
        def records(i,format):
            return list(struct.iter_unpack("<"+format,lumps[start+i][1]))
        self.things=records(1,"hhhhh")
        self.lines=records(2,"7H")
        self.sides=records(3,"hh8s8s8sH")
        self.vertices=records(4,"hh")
        self.segs=records(5,"6H")
        self.subs=records(6,"HH")
        self.nodes=records(7,"12hHH")
        self.sectors=records(8,"hh8s8shhh")
        self.origin=tuple((max(axis)+min(axis))//2 for axis in zip(*self.vertices))
        assert len(self.sectors)<=255 and LINES+len(self.lines)*16<=SECTORS
        self.neighbors=[[] for s in self.sectors]
        self.directed=[[] for s in self.sectors]
        for *_,front,back in self.lines:
            if back!=65535:
                a=self.sides[front][5]
                b=self.sides[back][5]
                if a!=b:
                    self.neighbors[a].append(b)
                    self.neighbors[b].append(a)
                    self.directed[a].append(b)
        for i,(lo,hi,bot,top,light,kind,tag) in enumerate(self.sectors):
            flats=media.flat(name(bot))+256*media.flat(name(top))
            dark=min([light]+[self.sectors[j][4] for j in self.neighbors[i]])
            self.bank.put(SECTORS+i*8,lo,hi,flats,light+256*kind,tag,dark)
        self.next_action=ACTIONS
        self.uses=[]
        for i,(u,v,bits,special,tag,front,back) in enumerate(self.lines):
            a,b=self.vertices[u],self.vertices[v]
            x,y=self.xy(*a)
            q,r=self.xy(*b)
            near=self.sides[front][-1]
            far=self.sides[back][-1] if back!=65535 else 255
            flags=bits&255
            triggers=1 if special in MANUAL|PRESS else 2 if special in WALK else 3 if special==46 else 0
            if special and special!=48 and not triggers:
                raise ValueError(f"Unexpected trigger {special}")
            ptr=self.action(special,tag,near,far) if triggers else 0
            self.bank.put(LINES+i*16,(x&32767)|((back==65535)<<15),y,q,r,
                          round(math.dist(a,b)),near+256*far,*self.side(front,bits,special),
                          *self.side(back,bits,special),flags|triggers<<8|KEYS.get(special,0)<<10,ptr)
            if special:
                self.uses.append((i,special,tag,ptr))
        boss=self.action(23,666,0,0) if index==8 else 0
        things=[]
        types={t[0]:i for i,t in enumerate(KINDS,1)}
        for x,y,angle,kind,mask in self.things:
            if kind==1:
                self.spawn=(*self.xy(x,y),round(angle*1024/360)&1023,self.sector(x,y))
            elif kind not in (2,3,4,11,14) and not mask&16:
                k=types[kind]
                things.append((*self.xy(x,y),self.sector(x,y),k,KINDS[k-1][2],
                               round(angle/45)&7,mask,0))
        # Keep shootable objects first to fit their changeable state in local RAM.
        things.sort(key=lambda obj:obj[3]>7)
        assert len(things)<=512
        # The raw directory can contain mutually exclusive skill variants.
        # Validate what the G16 will actually put into its fixed arrays.
        for skill in (1,2,4):
            live=[o for o in things if o[6]&skill]
            if len(live)>448 or sum(bool(o[4]) for o in live)>208:
                raise ValueError(f"E1M{index} exceeds G16 object memory")
        if len(self.lines)>85*16 or len(self.lines)+448+10>2048:
            raise ValueError(f"E1M{index} exceeds the trigger or segment table")
        for i,record in enumerate(things):
            self.bank.put(THINGS+8*i,*record)
        self.bank.put(0,*self.spawn,len(self.lines),len(self.sectors),len(things),boss,
                      sum(s[5]==9 for s in self.sectors))
        self.objects=things
        self.bank.put(0x8000,len(self.nodes))
        for i,(x,y,dx,dy,*_,a,b) in enumerate(self.nodes):
            def child(c):
                return 0x8000|self.leaf(c) if c&0x8000 else c
            self.bank.put(0x8008+8*i,*self.xy(x,y),dx,dy,child(a),child(b))
        self.chart()
        effects=[]
        for i,(_,_,floor,_,light,special,_) in enumerate(self.sectors):
            if name(floor).startswith("NUKAGE") or special in (1,2,3,4,8,12,13,17):
                low=min([light]+[self.sectors[j][4] for j in self.neighbors[i]])
                effects.append(i+(max(0,13-(light>>4))<<8)+(max(0,13-(low>>4))<<12))
        assert len(effects)<224
        self.bank.put(11,len(effects))
        self.bank.put(32,*effects)
        assert self.next_action<0x8000

    def chart(self):
        # Store a compact, north-up automap in the unused tail of this map
        # bank. The player, keys and markers are projected by the G16 at run time.
        assert 0x8008+8*len(self.nodes)<=0xa000
        points=[self.xy(*xy) for xy in self.vertices]
        factor=min((span<<15)//max(map(abs,axis)) for span,axis in zip((151,61),zip(*points)))
        def project(i):
            x,y=points[i]
            return 160+(x*factor>>15),81-(y*factor>>15)
        p=bytearray(320*148)
        for x in range(320):
            for y in range(14,148):
                if not ((x-160)%16 or (y-81)%16):
                    p[x*148+y]=106
        strokes=[]
        for u,v,flags,special,tag,front,back in self.lines:
            if flags&128:
                continue
            if special in (11,51):
                weight,pen=5,112
            elif special in KEYS:
                weight,pen=4,{1:197,2:176,4:160}[KEYS[special]]
            elif special in MANUAL|PRESS:
                weight,pen=3,248
            elif back==65535 or flags&32:
                weight,pen=2,177
            else:
                a,b=(self.sectors[self.sides[j][5]] for j in (front,back))
                if a[:2]==b[:2] and not flags&1:
                    continue
                weight,pen=1,100 if a[0]!=b[0] else 40
            strokes.append((weight,pen,u,v))
        for _,pen,u,v in sorted(strokes):
            stroke(p,148,project(u),project(v),pen)
        before=self.media.ptr
        self.media.ptr=self.bank.base+0x14000
        pic=self.media.add_picture(f"MAP{self.number}",320,148,0,0,p)
        assert self.media.ptr<=self.bank.base+0x20000
        self.media.ptr=before
        self.bank.put(9,factor,pic)

    def xy(self,x,y):
        a,b=(x-self.origin[0])*2,(y-self.origin[1])*2
        assert max(abs(a),abs(b))<16384
        return a,b

    def leaf(self,n):
        line,side=self.segs[self.subs[n&32767][1]][3:5]
        return self.sides[self.lines[line][5+side]][-1]

    def sector(self,x,y):
        index=len(self.nodes)-1
        while index<32768:
            nx,ny,dx,dy,*_,a,b=self.nodes[index]
            index=a if dx*(y-ny)<dy*(x-nx) else b
        return self.leaf(index)

    def side(self,index,bits,special):
        if index==65535:
            return (0,0,0,0)
        u,v,upper,lower,mid,_=self.sides[index]
        def tex(s):
            return self.media.tex.get(name(s),0)
        flags=(bits>>3&3) | ((special==48)<<2)
        return u,v,tex(mid)|tex(upper)<<8,tex(lower)|flags<<8

    def action(self,special,tag,front,back):
        """Resolve each trigger to sector numbers and destinations. G16 runs the movers."""
        targets=([back] if special in MANUAL else
                 [i for i,s in enumerate(self.sectors) if tag and s[-1]==tag])
        jobs=[]
        if special==97:
            for x,y,angle,thing,_ in self.things:
                sec=self.sector(x,y)
                if thing==14 and self.sectors[sec][-1]==tag:
                    jobs=[(sec,7|((round(angle/45)&7)<<8),*self.xy(x,y))]
                    break
            assert jobs
            targets=[]
        for i in targets:
            lo,hi,flat,*_=self.sectors[i]
            near=self.neighbors[i] or [i]
            base=min(self.sectors[n][0] for n in near)
            top=min(self.sectors[n][1] for n in near)
            other=0
            if special in (1,26,27,28,63,90):
                op,height=1,top-4
            elif special in (2,31,32,33,34,46,86,103):
                op,height=2,top-4
            elif special in (16,76):
                op,height=3,lo
            elif special in (62,88):
                op,height=4,min(lo,base)
            elif special in (23,82):
                op,height=5,min(lo,base)
            elif special in (36,70,98):
                height=max(self.sectors[n][0] for n in near)
                if height!=lo:
                    height+=8
                op=5
            elif special in (5,91):
                op,height=5,min(hi,top)
            elif special in (18,20,22):
                op,height=5,min((self.sectors[n][0] for n in near if self.sectors[n][0]>lo),default=lo)
                if special!=18:
                    other=front+1
            elif special==35:
                op,height=6,35
            elif special in (7,8):
                seen=set()
                while i is not None and i not in seen:
                    seen.add(i)
                    lo+=8
                    jobs.append((i,5,lo,0))
                    i=next((j for j in self.directed[i] if self.sectors[j][2]==flat),None)
                continue
            elif special==9:
                ring=near[0]
                outer=next(j for j in self.neighbors[ring] if j!=i)
                height=self.sectors[outer][0]
                jobs.append((ring,5,height,outer+1))
                op=5
            elif special in (11,51):
                continue
            else:
                raise ValueError(f"Unhandled E1 special {special}")
            jobs.append((i,op,height,other))
        at=self.next_action
        self.bank.put(at,special,len(jobs))
        self.next_action+=2
        for row in jobs:
            self.bank.put(self.next_action,*row)
            self.next_action+=4
        return at


if __name__=="__main__":
    Media().write()
