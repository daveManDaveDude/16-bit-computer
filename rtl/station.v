// Beacon's local disc. The flash is a standard mode-0 peripheral after DONE.
// One clock domain. A request transfers 8, 24 or 32 bits, MSB first. CS can
// stay asserted while SDRAM refresh or the display delays the following word.
module station_spi(
    input clk,reset,start,finish, input [5:0] count, input [31:0] value,
    input clear_crc, input [1:0] checksum,
    output reg done=0, output reg [31:0] rx=0, output reg [31:0] crc=32'hffffffff,
    output reg cs=1, output reg sck=0, output mosi, input miso
);
    reg [5:0] left=0;
    reg [1:0] phase=0;
    reg [31:0] shift=0;
    reg ending=0;
    assign mosi=shift[31];
    wire bit_in=checksum[1] ? mosi : miso;
    always @(posedge clk) begin
        done<=0;
        if(reset)begin
            left<=0;ending<=0;cs<=1;sck<=0;phase<=0;shift<=0;crc<=32'hffffffff;
        end else begin
            if(clear_crc)crc<=32'hffffffff;
            if(ending)begin
                cs<=1;
                ending<=0;
                done<=1;
            end else if(start)begin
                cs<=0;
                left<=count;
                shift<=value;
                phase<=0;
            end else if(left!=0) begin
                phase<=phase+1'b1;
                if(phase==1)begin
                    sck<=1;
                    rx<={rx[30:0],miso};
                    // CRC-32/MPEG-2 covers exactly the bits on the pin.
                    if(|checksum)crc<={crc[30:0],1'b0}^
                        ((crc[31]^bit_in) ? 32'h04c11db7 : 32'd0);
                end
                if(phase==3)begin
                    sck<=0;
                    shift<={shift[30:0],1'b0};
                    left<=left-1'b1;
                    if(left==1)begin
                        ending<=finish;
                        done<=!finish;
                    end
                end
            end
        end
    end
endmodule

// The local volume replaces the PC mount in the standalone hardware only.
// Slot 0 holds preferences. Slots 1..8 each have two independent snapshots.
// The only erase/program addresses are constructed below, never supplied by
// the G16 or debugger. See docs/flash-disc.md for the on-flash format.
module local_disc #(
    parameter PREF_CLOCKS=54000000, parameter POLL_LIMIT=900000,
    parameter SYSTEM_WORDS=98304
)(
    output flash_cs,flash_clk,flash_mosi,input flash_miso,
    input clk,reset,ready, input strobe, input [15:0] cmd,argument,tag,
    input [511:0] payload, input [1:0] pass, input failed, input [1:0] mode,
    input [5:0] settings, input save, input [3:0] file_id, output [639:0] view,
    output reg mounted=0, output reg [5:0] initial_prefs=0,
    output [15:0] calendar, output reg [3:0] status=0, output online,
    output reg [5:0] progress=0,
    output busy, output [20:0] addr, output writing,
    output [31:0] data, input ack, input [31:0] result
);
    localparam WAIT_RAM=0,IDENT=1,CHIP=2,READ_SYS=3,SYS_WORD=4,SYS_MEM=5,
        SYS_ACK=6,MARK=7,CHECK=8,FIRST=9,HEADER=10,MAGIC=11,VERSION=12,
        SUM=13,COMPLEMENT=14,CHOOSE=15,RECORD=16,LOAD=17,BODY=18,
        COPY=19,COPY_ACK=20,COMPARE=21,ACCEPT=22,NEXT=23,IDLE=24,
        SR1=25,SR2=26,ARM=27,LATCH=28,OP=29,REQUEST=30,STORE=31,
        H0=32,H1=33,H2=34,H3=35,POLL=36,POLLED=37,WRITTEN=38,
        GOOD=39,FAULT=40,STOP=41,DISARM=42,PROTECT=43,PROTECTED=44,
        ENABLED=45,ENABLE_CHECK=46,ENABLED_ACK=47;
    localparam ERASE=0,PROGRAM=1,COMMIT=2;
    reg [5:0] state=WAIT_RAM;
    reg start=0,finish,pending=0,clear_crc=0;
    reg [1:0] checksum;
    reg [5:0] count;
    reg [31:0] value;
    wire done;
    wire [31:0] rx,crc;
    station_spi spi(clk,reset,start,finish,count,value,clear_crc,checksum,
                    done,rx,crc,flash_cs,flash_clk,flash_mosi,flash_miso);
    task issue;
        input [31:0] word;
        input [5:0] bits;
        input last;
        input [1:0] fold;
        input [5:0] after_word;
        begin
            value<=word;count<=bits;finish<=last;checksum<=fold;
            start<=1;pending<=1;state<=after_word;
        end
    endtask

    reg ram=0,put=0;
    reg [20:0] location;
    reg [16:0] cursor=0;
    reg [3:0] slot=0,wanted=0;
    reg [15:0] ticket=0;
    wire [2:0] file_index=slot[2:0]-1'b1;
    wire [639:0] debug_view;
    wire debug_busy;
    wire [20:0] debug_addr;
    wire peek=strobe && cmd[15:1]==15'h5881 && state==IDLE && !save;
    // Preserve read-only memory inspection and Save Editor Copy. No USB
    // transfer, mount, clock lease or save acknowledgement can change the disc.
    beacon_host debug(clk,reset,ready,peek,cmd,argument,tag,payload,pass,failed,
        mode,settings,1'b0,4'd0,debug_view,,,,,,,debug_busy,debug_addr,,,ack && debug_busy,result);
    assign calendar=16'hffff;
    assign online=mounted;
    assign busy=ram || debug_busy;
    assign writing=ram && put;
    assign addr=debug_busy ? debug_addr : location;
    assign data=rx;
    wire occupied=debug_busy || (state!=IDLE && state!=STOP);
    assign view={16'h4243,pass,failed,mode,mounted,occupied,ready,2'b01,settings,
                 ticket,progress,1'b0,debug_view[584],status,wanted,debug_view[575:0]};

    reg [8:0] active=0;
    reg [15:0] generation[0:8];
    reg side=0,valid_a,valid_header,overlay=0,fallback=0;
    reg [15:0] version_a,version_b,version;
    reg [31:0] crc_a,crc_b,expected;
    reg [1:0] operation;
    reg [2:0] sector;
    reg [19:0] polls;
    reg [25:0] stable=0;
    reg [5:0] previous=0;
    reg pref_failed=0;
    reg [11:0] last;
    reg odd;
    wire [15:0] delta=version_b-version_a;
    wire newer_b=valid_header && (!valid_a || !delta[15]);
    wire [31:0] magic={28'h4243461,slot};
    // Config at 0, immutable media at 1 MiB, writes confined to 2 MiB + slots.
    wire [8:0] bank={4'h2,slot,side};
    wire [23:0] header={bank,15'd0};
    wire [23:0] body={bank,3'd1,12'd0};
    wire [2:0] page_sector=3'd1+{1'b0,cursor[11:10]};
    wire [23:0] page={bank,page_sector,cursor[9:6],8'd0};
    wire [31:0] clean=cursor[11:0]>last ? 0 :
                      (cursor[11:0]==last && odd) ? {16'd0,result[15:0]} : result;
    wire [15:0] length=result[15:0];
    wire [15:0] end_index=(length+16'd31)>>1;
    always @(posedge clk) begin
        start<=0;
        clear_crc<=0;
        if(reset)begin
            state<=WAIT_RAM;
            mounted<=0;progress<=0;pending<=0;ram<=0;put<=0;
            initial_prefs<=0;status<=0;slot<=0;wanted<=0;ticket<=0;
            previous<=0;stable<=0;active<=0;pref_failed<=0;
        end else begin
            if(!mounted || settings!=previous || settings==initial_prefs)
                stable<=0;
            else if(stable<PREF_CLOCKS)stable<=stable+1'b1;
            previous<=settings;
            if(settings!=previous)pref_failed<=0;
            if(save && mounted)begin
                wanted<=file_id;
                ticket<=ticket+1'b1;
                status<=file_id==0 ? 0 : file_id<=8 ? 1 : 3;
            end
            if(pending)begin
                if(done)pending<=0;
            end else case(state)
                WAIT_RAM: if(ready && pass==3 && !failed)begin
                    progress<=1;
                    issue(32'h9f000000,8,0,0,IDENT);
                end
                IDENT: issue(0,24,1,0,CHIP);
                CHIP: if(rx[23:0]!=24'h0b4017)begin progress<=60;state<=STOP;end
                      else state<=READ_SYS;
                READ_SYS: begin
                    cursor<=0;
                    clear_crc<=1;
                    issue(32'h03100000,32,0,0,SYS_WORD);
                end
                SYS_WORD: issue(0,32,0,1,SYS_MEM);
                SYS_MEM: begin
                    location<={4'd0,cursor};ram<=1;put<=1;
                    state<=SYS_ACK;
                end
                SYS_ACK: if(ack)begin
                    ram<=0;
                    progress<=1+cursor[16:12];
                    cursor<=cursor+1'b1;
                    if(cursor==SYSTEM_WORDS-1)issue(0,32,0,0,MARK);
                    else state<=SYS_WORD;
                end
                MARK: begin
                    valid_header<=rx==32'h42324401;
                    issue(0,32,1,0,CHECK);
                end
                CHECK: if(!valid_header || rx!=crc)begin progress<=61;state<=STOP;end
                       else begin slot<=0;state<=FIRST;end
                FIRST: begin
                    progress<=26+slot;
                    generation[slot]<=0;active[slot]<=1;
                    side<=0;state<=HEADER;
                end
                HEADER: issue({8'h03,header},32,0,0,MAGIC);
                MAGIC: issue(0,32,0,0,VERSION);
                VERSION: begin
                    valid_header<=rx==magic;
                    issue(0,32,0,0,SUM);
                end
                SUM: begin
                    valid_header<=valid_header && rx[31:16]==~rx[15:0];
                    version_b<=rx[15:0];
                    issue(0,32,0,0,COMPLEMENT);
                end
                COMPLEMENT: begin
                    crc_b<=rx;
                    issue(0,32,1,0,CHOOSE);
                end
                CHOOSE: begin
                    valid_header<=valid_header && crc_b==~rx;
                    if(mounted)state<=GOOD;
                    else if(!side)begin
                        valid_a<=valid_header && crc_b==~rx;
                        version_a<=version_b;crc_a<=crc_b;
                        side<=1;state<=HEADER;
                    end else state<=RECORD;
                end
                RECORD: if(valid_a || valid_header)begin
                    side<=newer_b;
                    version<=newer_b ? version_b : version_a;
                    expected<=newer_b ? crc_b : crc_a;
                    fallback<=valid_header && valid_a;
                    overlay<=0;
                    state<=slot==0 ? ACCEPT : LOAD;
                end else state<=NEXT;
                LOAD: begin
                    cursor<=0;
                    clear_crc<=1;
                    issue({8'h03,body},32,0,0,BODY);
                end
                BODY: issue(0,32,cursor==4095,1,COPY);
                COPY: begin
                    if(overlay)begin
                        location<={6'b000010,file_index,cursor[11:0]};
                        ram<=1;put<=1;state<=COPY_ACK;
                    end else begin
                        cursor<=cursor+1'b1;
                        state<=cursor==4095 ? COMPARE : BODY;
                    end
                end
                COPY_ACK: if(ack)begin
                    ram<=0;cursor<=cursor+1'b1;
                    state<=cursor==4095 ? COMPARE : BODY;
                end
                COMPARE: if(mounted)begin
                    if(crc==expected)begin operation<=COMMIT;state<=SR1;end
                    else state<=FAULT;
                end else if(crc==expected)begin
                    overlay<=1;
                    state<=overlay ? ACCEPT : LOAD;
                end else if(fallback && !overlay)begin
                    side<=!side;fallback<=0;
                    version<=side ? version_a : version_b;
                    expected<=side ? crc_a : crc_b;
                    state<=LOAD;
                end else begin progress<=62;state<=STOP;end
                ACCEPT: begin
                    active[slot]<=side;generation[slot]<=version;
                    if(slot==0 && expected[31:6]==0 && expected[1:0]!=3)
                        initial_prefs<=expected[5:0];
                    state<=NEXT;
                end
                NEXT: if(slot==8)begin
                    progress<=40;mounted<=1;state<=IDLE;
                end else begin slot<=slot+1'b1;state<=FIRST;end
                IDLE: if(!debug_busy && !peek && !save)begin
                    if(status==1 || (!pref_failed && stable==PREF_CLOCKS && previous==settings &&
                                      settings!=initial_prefs && settings[1:0]!=3))begin
                        slot<=status==1 ? wanted : 0;
                        expected<={26'd0,settings};
                        state<=ARM;
                    end
                end
                ARM: begin
                    side<=!active[slot];version<=generation[slot]+1'b1;
                    operation<=ERASE;sector<=0;cursor<=0;overlay<=0;
                    clear_crc<=1;
                    if(slot>8)state<=FAULT;
                    else issue(32'h35000000,8,0,0,PROTECT);
                end
                PROTECT: issue(0,8,1,0,PROTECTED);
                PROTECTED: if(|rx[7:6])state<=FAULT;else state<=SR1;
                SR1: issue(32'h05000000,8,0,0,SR2);
                SR2: issue(0,8,1,0,LATCH);
                LATCH: if(rx[7:0]!=0 || slot>8 || side==active[slot])state<=FAULT;
                       else issue(32'h06000000,8,1,0,ENABLED);
                ENABLED: issue(32'h05000000,8,0,0,ENABLE_CHECK);
                ENABLE_CHECK: issue(0,8,1,0,ENABLED_ACK);
                ENABLED_ACK: state<=rx[7:0]==2 ? OP : DISARM;
                OP: begin
                    polls<=0;
                    if(operation==ERASE && sector<=4)
                        issue({8'h20,bank,sector,12'd0},32,1,0,POLL);
                    else if(operation==PROGRAM && slot!=0 && cursor<4096)
                        issue({8'h02,page},32,0,0,REQUEST);
                    else if(operation==COMMIT)issue({8'h02,header},32,0,0,H0);
                    else state<=DISARM;
                end
                REQUEST: begin
                    location<={9'h00a,cursor[11:0]};put<=0;ram<=1;
                    state<=STORE;
                end
                STORE: if(ack)begin
                    ram<=0;
                    if(cursor==0)begin last<=end_index[11:0];odd<=length[0];end
                    cursor<=cursor+1'b1;
                    issue(cursor==0 ? result : clean,32,&cursor[5:0],2,
                          (&cursor[5:0]) ? POLL : REQUEST);
                end
                H0: issue(magic,32,0,0,H1);
                H1: issue({~version,version},32,0,0,H2);
                H2: issue(expected,32,0,0,H3);
                H3: issue(~expected,32,1,0,POLL);
                POLL: issue(32'h05000000,8,0,0,POLLED);
                POLLED: issue(0,8,1,0,WRITTEN);
                WRITTEN: if(rx[0] && polls<POLL_LIMIT)begin
                    polls<=polls+1'b1;state<=POLL;
                end else if(rx[7:0]!=0)state<=DISARM;
                else if(operation==ERASE)begin
                    if(slot==0)operation<=COMMIT;
                    else if(sector==4)operation<=PROGRAM;
                    else sector<=sector+1'b1;
                    state<=SR1;
                end else if(operation==PROGRAM)begin
                    if(cursor==4096)begin expected<=crc;state<=LOAD;end
                    else state<=SR1;
                end else state<=HEADER;
                GOOD: if(valid_header && version_b==version && crc_b==expected)begin
                    active[slot]<=side;generation[slot]<=version;
                    if(slot==0)initial_prefs<=expected[5:0];
                    else status<=2;
                    state<=IDLE;
                end else state<=FAULT;
                DISARM: issue(32'h04000000,8,1,0,FAULT);
                FAULT: begin
                    if(slot!=0)status<=3;
                    else pref_failed<=1;
                    stable<=0;
                    state<=IDLE;
                end
                STOP: ;
                default: state<=STOP;
            endcase
        end
    end
endmodule
