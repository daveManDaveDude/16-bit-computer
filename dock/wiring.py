"""Expose a few internal memory ports of the independent, TV-tested images.

The original files are also inputs to the manifests for 55D9 and E863.
Keep them byte-for-byte reproducible. Only the resident target uses these
adapters. Both simulation and synthesis read the same generated modules.
"""
from tools.fpga import ROOT
from . import WORK
from .software import edit

ADAPTERS = ["d16/draw.v","d16/memory.v","rtl/display.v", "rtl/station.v", "d16/gpu.v", "d16/rays.v", "d16/pcm.v", "rtl/effects.v"]


def fractional_depth(text):
    """Sort with sixteen sub-unit bits. The G16 and painter still see integer depth.

    Two surfaces near a corner may be less than a unit apart. Breaking a
    false tie by map order lets a farther wall claim the entire floor.
    Keep the restoring divider running for another sixteen clocks for
    display rays only. Freeze U after its usual fifteen steps. Keep the
    old order and time for gameplay queries (the last step is then 16).
    """
    edits = (
        ("reg [40:0] sorted", '(* ram_style="distributed" *) reg [56:0] sorted'),
        ("reg [40:0] h;", "reg [56:0] h;"),
        ("reg [14:0] qt,qu,limit;", "reg [30:0] qt;\n    reg [14:0] qu,limit;"),
        ("reg [3:0] left;", "reg [4:0] left;"),
        ("wire [14:0] next_t={qt[13:0],!delta_t[34]};",
         """wire [30:0] quotient={qt[29:0],!delta_t[34]};
    wire [30:0] next_t=query && left==16 ? {quotient[14:0],16'd0} : quotient;
    wire [30:0] previous={depth,h[56:41]};"""),
        ("wire shift=slot!=0 && depth>qt;", "wire shift=slot!=0 && previous>qt;"),
        ("wire [40:0] hit={!t[31],p5,qt,", "wire [56:0] hit={qt[15:0],!t[31],p5,qt[30:16],"),
        ("left<=14;", "left<=30;"),
        ("ru<=delta_u[34] ? ru<<1 : delta_u<<1;\n                    qt<=next_t; qu<=next_u;",
         """qt<=next_t;
                    if(left[4])begin
                        ru<=delta_u[34] ? ru<<1 : delta_u<<1;
                        qu<=next_u;
                    end"""),
        ("if(!left)begin", "if(!left || (query && left==16))begin"),
        ("if(next_t>limit || (hits==64 && next_t>=depth))",
         "if(next_t[30:16]>limit || (hits==64 && next_t>=previous))"),
        ("if(!query && solid5)limit<=next_t;", "if(!query && solid5)limit<=next_t[30:16];"),
    )
    for original, replacement in edits:
        text = edit(text, original, replacement)
    return text


def isolate_rays(text):
    """Avoid two determinant products for every off-ray line.

    Evaluate the two side tests in the gap between segment advances.
    Only put new data on the determinant multipliers for a possible
    intersection. This keeps all five pipeline positions and stalls.
    """
    text=edit(text,"a0,a1,b0,b1,t0,t1,f0", "a0,a1,b0,b1,f0")
    text=edit(text,"    wire [10:0] vertex=", """    reg signed [31:0] side_a,side_b;
    reg signed [15:0] tax,tay,tbx,tby;
    wire signed [31:0] t0=tax*tby,t1=tay*tbx;
    wire signed [31:0] next_a=a0-a1,next_b=b0-b1;
    wire straddle=next_a[31]!=next_b[31];
    wire determinant=advance && !cull && live[2] && straddle;
    always @(posedge clk)begin
        if(gap)begin
            a0<=ax*ry; a1<=ay*rx;
            b0<=bx*ry; b1<=by*rx;
        end
        if(determinant)begin
            tax<=ax; tay<=ay; tbx<=bx; tby<=by;
        end
    end
    wire [10:0] vertex=""")
    text=edit(text,"""            a0<=ax*ry; a1<=ay*rx;
            b0<=bx*ry; b1<=by*rx;
            t0<=ax*by; t1<=ay*bx;""","""            side_a<=next_a;
            side_b<=next_b;""")
    text=edit(text,"a<=a0-a1;\n            b<=b0-b1;","a<=side_a;\n            b<=side_b;")
    # Keep the texture projection and span multipliers quiet while
    # the sorter is reading and moving its own intermediate entries.
    text=edit(text,"assign id={h[40]", "wire [40:0] visible_hit=state==IDLE ? h[40:0] : 41'd0;\n    assign id={visible_hit[40]")
    text=edit(text,"4'b0,h[39:29]","4'b0,visible_hit[39:29]")
    text=edit(text,"assign depth=h[28:14];","assign depth=visible_hit[28:14];")
    text=edit(text,"assign u=h[13:0];","assign u=visible_hit[13:0];")
    text=edit(text,"previous={depth,h[56:41]}", "previous={h[28:14],h[56:41]}")
    # A full list tests the farthest hit first. The subsequent read
    # starts insertion one position to its left.
    text=edit(text,"wire [5:0] lookup=state==DIVIDE ? tail-1'b1 :", """wire final_bit=!left || (query && left==16);
    wire [5:0] lookup=state==DIVIDE ? (hits==64 && !final_bit ? 6'd63 : tail-1'b1) :""")
    return text


def adapt():
    WORK.mkdir(parents=True,exist_ok=True)
    for path in ADAPTERS:
        text=(ROOT/path).read_text(encoding="ascii")
        if path == "d16/memory.v":
            # DQ is valid only on SAMPLE. Keep the shared 32-bit read
            # bus quiet on turnarounds, writes, refresh and idle cycles.
            text=edit(text,"always @(posedge clk)result<=IO_sdram_dq;",
                      "always @(posedge clk)if(state==SAMPLE)result<=IO_sdram_dq;")
        elif path == "d16/draw.v":
            # The CPU is waiting for SHOW throughout the span. Fetch
            # an aligned texture word only once for adjacent texels.
            text=edit(text,"    wire advance=(state==RUN && skip) || (state==FETCH && ack);",
                      """    reg cached;
    reg [20:0] cache_addr;
    reg [31:0] cache_word;
    wire cache_hit;
    wire advance=(state==RUN && skip) || (state==FETCH && (ack || cache_hit));""")
            text=edit(text,"    wire [7:0] byte_in=q[ptr[1:0]*8+:8];",
                      """    assign cache_hit=cached && ptr[22:2]==cache_addr;
    wire [31:0] source=cache_hit ? cache_word : q;
    wire [7:0] byte_in=source[ptr[1:0]*8+:8];
    always @(posedge clk)begin
        if(reset || init)cached<=0;
        else if(state==FETCH && ack)begin
            cached<=1;
            cache_addr<=ptr[22:2];
            cache_word<=q;
        end
    end""")
            text=edit(text,"wire hit=state==FETCH && ack &&", "wire hit=state==FETCH && (ack || cache_hit) &&")
            text=edit(text,"assign req=state==FETCH ||", "assign req=(state==FETCH && !cache_hit) ||")
            # Only a successful fetch uses the shade table. The
            # projection ROM is consumed one cycle after a plane hit.
            text=edit(text,"        four<=colors[{intensity,pen[7:2]}];", "        if(hit)four<=colors[{intensity,pen[7:2]}];")
            text=edit(text,"        tint<=pen;\n        target<=y;\n        bypass<=raw;", """        if(hit)begin
            tint<=pen;
            target<=y;
            bypass<=raw;
        end""")
            text=edit(text,"factor<=reciprocal[next_y];","if(state==RUN && !skip && in_plane)factor<=reciprocal[next_y];")
            text=edit(text,"sky_u<=angle-horizon[x];","if(init)sky_u<=angle-horizon[x];")
        elif path == "rtl/station.v":
            # Same files, same redundant records. Only the immutable
            # system read moves. Freeze at an idle boundary before lending SPI.
            text=edit(text,"32'h03100000","32'h03290000")
            text=edit(text,"input [31:0] result\n);",
                      "input [31:0] result, input freeze, output idle\n);")
            text=edit(text,"assign calendar=16'hffff;",
                      "assign idle=state==IDLE && !pending && flash_cs;\n    assign calendar=16'hffff;")
            text=edit(text,"IDLE: if(!debug_busy","IDLE: if(!freeze && !debug_busy")
        elif path == "d16/pcm.v":
            # The shared bridge and the sampled/oscillator selector live outside the PCM mixer.
            text=text[:text.index("// The existing audio packetiser")]
        elif path == "rtl/effects.v":
            text=edit(text,"module effects(","module vesper_effects(")
        elif path == "rtl/display.v":
            text=edit(text,",input [3:0] sea",",input [3:0] sea, output [14:0] art_addr, input [3:0] texel")
            text=edit(text,"reg [3:0] atlas[0:20479];", "assign art_addr=tex_addr;")
            for fragment in ("    reg [3:0] texel;", '    initial $readmemh("build/tiles.hex",atlas);',
                             "        texel <= atlas[tex_addr];"):
                text=edit(text,fragment+"\n","")
        else:
            ports=""",
    input pixel, refill, input [12:0] refill_at,
    input [14:0] art_addr, icon_addr, output [3:0] texel, icon"""
            if path == "d16/gpu.v":
                text=edit(text,"input ack, input [31:0] q\n);","input ack, input [31:0] q"+ports+"\n);")
                # The wait after every fortieth column rebuilds the geometry
                # list, preserving segment order and the current ray vector.
                text=edit(text,"    reg [8:0] x;", """    reg [8:0] x,last_column;
    reg [2:0] section;""")
                text=edit(text,"else if(show)begin", """else if(show)begin
                    section<=0;
                    last_column<=39;""")
                text=edit(text,"            CULL:begin","            CULL:begin\n                if(section==0)begin")
                text=edit(text,"                x<=0;\n                state<=CULL_WAIT;",
                          "                x<=0;\n                end\n                state<=CULL_WAIT;")
                text=edit(text,"                state<=x==319 ? FINISH : COLUMN;", """                if(x==319)state<=FINISH;
                else if(x==last_column)begin
                    section<=section+1'b1;
                    last_column<=last_column+9'd40;
                    state<=CULL;
                end else state<=COLUMN;""")
                text=edit(text,"hit_id,hit_depth,hit_u);",
                          "hit_id,hit_depth,hit_u,\n        pixel,refill,refill_at,art_addr,icon_addr,texel,icon,q[26:0],{1'b1,section});")
            else:
                text=edit(text,"output [13:0] u\n);","output [13:0] u"+ports+", input [26:0] restore, input [3:0] zone\n);")
                for fragment in ("    reg [63:0] points[0:2047];","    reg [10:0] list[0:2047];",
                                 "        if(we) points[wr]<=line;","            from_list<=list[cur[10:0]];",
                                 "            seg<=points[vertex];"):
                    text=edit(text,fragment+"\n","")
                text=fractional_depth(text)
                # Space the segment pipeline enables. The query still
                # stops on the same candidate and resumes exactly once.
                text=edit(text,"    wire advance=(state==SCAN && !candidate) || state==RESUME;",
                          """    reg gap;
    wire advance=(state==SCAN && !candidate && !gap) || state==RESUME;
    always @(posedge clk) gap<=!reset && advance;""")
                text=isolate_rays(text)
                text=edit(text,"wire add_visible=state==SCAN && cull &&",
                          "wire add_visible=state==SCAN && !gap && cull &&")
                text=edit(text,"    wire add_visible=", """    wire la,lb,ra,rb;
    dock_limits va(a,f,zone[2:0],cull,la,ra);
    dock_limits vb(b,g,zone[2:0],cull,lb,rb);
    wire excluded=zone[3] && ((la && lb) || (ra && rb));
    wire add_visible=""")
                text=edit(text,"!(outside_left||outside_right)", "!(outside_left||outside_right||excluded)")
                # F and G select the visible set in the cull pass. Keep
                # their four multiplier inputs still on the other rays.
                text=edit(text, "    wire [10:0] vertex=", """    wire signed [15:0] cax=cull ? ax : 16'sd0, cay=cull ? ay : 16'sd0;
    wire signed [15:0] cbx=cull ? bx : 16'sd0, cby=cull ? by : 16'sd0;
    wire [10:0] vertex=""")
                for name in ("ax","ay","bx","by"):
                    text=edit(text,"<="+name+"*r"+name[1], "<=c"+name+"*r"+name[1])
                text=edit(text,"reg [10:0] from_list,p1", "wire [10:0] from_list;\n    reg [10:0] p1")
                text=edit(text,"reg [63:0] seg;", "wire [63:0] seg;")
                text=edit(text,"always @(posedge clk) if(add_visible) list[visible[10:0]]<=p5;",
                          """dock_cache cache(clk,pixel,advance,reset,we,wr,vertex,line,seg,
        add_visible,visible[10:0],p5,cur[10:0],from_list,
        refill,refill_at,restore,art_addr,icon_addr,texel,icon);""")
        (WORK/(ROOT/path).name).write_text(text,encoding="ascii",newline="\n")
