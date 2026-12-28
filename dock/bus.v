// Combined Beacon supervisor and G16 instruction/operand stores. Like
// beacon_system, the desktop yields by saving 4096 words then reloading
// its code and work RAM. The cartridge also borrows the two block stores,
// but keeps its own port decoder. A single G16 executes every instruction.
module dock_bus(
    input clk,boot, input [1:0] pass, input failed, output reg clear_scratch=0, output reg clear_heap=0,
    output reg mem=0, output reg [21:0] location, output reg writing,
    output reg [15:0] data, input ack, input [15:0] result,
    input [15:0] controls, input [7:0] character, input [7:0] point_high,
    input [10:0] mx, input [9:0] my, input cancel, output terminal,
    output [1:0] mode, output ready, output restart,
    input mounted, input [5:0] initial_prefs, input [3:0] save_status,
    output save, input [15:0] calendar, input online, input [5:0] progress,
    output desktop_cmd, desktop_put, input blitting,
    output list_write, output [8:0] list_addr, output [31:0] list_data,
    input page, output reg request=0, output reg guest_frame=0,
    output reg [7:0] count=0, output reg [1:0] style=0,
    input [11:0] inspect, output reg [15:0] inspected,
    output [13:0] pc, output [15:0] a,x,ir,
    output [4:0] sp,rp, output [1:0] phase, output retire, present, swap, fire,
    output reg [15:0] keys, ticks, port_out, cost, output reg excess=0,
    output [3:0] state,
    output slot, input playing, resume_os, damaged, output exit_game,
    input game_reset, game_enable, game_swap, input [15:0] game_keys, game_ticks, game_aux,
    output game_present, game_put, game_send, game_fire,
    input load_rom, input [13:0] rom_at, input [15:0] code_word,
    input clear_local, input [11:0] clear_at
);
    localparam START=0,ZERO_RAM=2,EXEC=3,SAVE=4,ERASE=5,
               FETCH=6,RESTORE=7,SYNC=8,CARTRIDGE=9;
    reg [3:0] step=START;
    assign state=step;
    assign slot=step==CARTRIDGE;
    reg [1:0] task_id=0,destination;
    assign mode=task_id;
    assign ready=step==EXEC;
    assign restart=boot || !ready;
    wire os=task_id==0,compiler=task_id==1,guest=task_id[1];
    wire [13:0] prog_addr,link;
    wire [11:0] ram_addr;
    wire [15:0] left;
    wire store,emit,send,halted;
    reg [15:0] rom[0:16383],ram[0:4095];
`ifdef STATION
    initial $readmemh("build/station-loader.hex",rom);
`else
    initial $readmemh("build/loader.hex",rom);
`endif
    reg [15:0] rom_q,ram_q;
    reg [13:0] cursor;
    reg [14:0] compiled;
    reg prime;
    wire [21:0] source=destination==3 ? 22'h008000 : destination==2 ? 22'h280000 :
                       destination==1 ? 22'h006000 : 0;
    wire [14:0] extent=destination==0 ? 15'd16384 :
                       destination==2 ? compiled : 15'd8192;
    wire [13:0] code_index=playing ? (load_rom ? rom_at : prog_addr) :
                           ready ? prog_addr : cursor;
    // Capture the operand at the start of phase two if a transaction
    // stalls retirement. This leaves the port free for inspection on
    // every cycle except operand fetch and an actual local store.
    reg delayed;
    reg [15:0] operand;
    wire debug_read=(ready || playing) && phase!=1 && !store;
    wire [11:0] local_index=playing && clear_local ? clear_at :
                            debug_read ? inspect : (playing || ready) ? ram_addr : cursor[11:0];
    reg sampled;
    always @(posedge clk) begin
        // Reading and writing are mutually exclusive. A stalled SHOW
        // can wait most of a frame before retiring. Leave the sixteen
        // program RAMs idle throughout that wait.
        if((step==FETCH && ack) || (playing && load_rom))
            rom[code_index]<=playing ? code_word : cursor<extent ? result : 16'd1;
        else if(!playing || phase!=2)rom_q<=rom[code_index];
        if(store || step==ZERO_RAM || (playing && clear_local) || (step==RESTORE && ack))
            ram[local_index]<=step==ZERO_RAM || (playing && clear_local) ? 16'd0 : (step==RESTORE ? result : a);
        ram_q<=ram[local_index];
        // Cartridge PUT also stalls the following local load on SDRAM.
        delayed<=phase==2 && !retire && (ready || playing);
        if(!delayed)operand<=ram_q;
        sampled<=debug_read;
        if(sampled)inspected<=ram_q;
    end

    // Hold a coherent input report for the entire CPU frame.
    reg [15:0] px,py,aux;
    reg [7:0] code;
    reg [15:0] last_out,loaded,read_value;
    reg has_out,stopped;
    reg [1:0] ext=0;
    reg [7:0] bank;
    reg [15:0] input_port;
    always @* begin
        case(port_out[3:0])
            1: input_port=px;
            2: input_port=py;
            3: input_port={8'd0,code};
            4: input_port={15'd0,mounted};
            5: input_port=last_out;
            6: input_port={12'd0,save_status};
            7: input_port=calendar;
            8: input_port={15'd0,failed};
            9: input_port={15'd0,has_out};
            10:input_port={15'd0,stopped};
            11:input_port={10'd0,initial_prefs};
            12:input_port={15'd0,online};
            13:input_port={10'd0,progress};
            14:input_port={15'd0,damaged};
            default: input_port=0;
        endcase
    end
    wire [15:0] input_data=ext==2 ? read_value : guest ? aux : input_port;
    assign terminal=guest && port_out[8];
    assign desktop_put=emit && os;
    assign desktop_cmd=send && os && ext==0 && a[15];
    assign save=send && os && ext==0 && a[15:4]==12'h300;
    wire launch=send && os && ext==0 && mounted &&
                ((a[15:2]==14'h800 && a[1:0]!=0) || a==16'h2004);
    wire load_os=send && os && ext==0 && mounted && a==16'h2000;
    // Compiled applications get 16 banks of private RAM. The familiar
    // cartridge display and keyboard ports survive memory transactions.
    wire heap_access=task_id==2 && a[15:4]==12'h7e0;
    reg abort_request;
    wire stop_now=!os && (halted || cancel || abort_request);

    reg page1=0,page2=0,pending=0;
    wire accepted=pending && page2==request;
    assign swap=present && accepted;
    wire enable=ready && !mem && !blitting && !stop_now;
    wire showing,put,sfx,output_port;
    assign exit_game=playing && halted;
    assign present=!playing && showing;
    assign emit=!playing && put;
    assign send=!playing && output_port;
    assign fire=!playing && sfx;
    assign game_present=playing && showing;
    assign game_put=playing && put;
    assign game_send=playing && output_port;
    assign game_fire=playing && sfx;
    g16 cpu(clk,playing ? game_reset : restart,playing ? game_enable : enable,
            prog_addr,rom_q,ram_addr,delayed ? operand : ram_q,store,
            playing ? game_keys : keys,playing ? game_ticks : ticks,
            playing ? game_aux : input_data,playing ? game_swap : accepted,
            showing,put,sfx,output_port,pc,a,x,sp,rp,halted,ir,phase,retire,left,link);

    reg [8:0] entries;
    reg [15:0] first,work;
    assign list_write=guest && emit && entries[0] && entries<510;
    assign list_addr={~request,entries[8:1]};
    assign list_data={a,first};
    always @(posedge clk) begin
        page1<=page;page2<=page1;
        if(boot)begin
            request<=0;
            guest_frame<=0;
            excess<=0;
        end
        if(restart)begin
            entries<=0;
            work<=0;
            ticks<=0;
            keys<=0;
            aux<=0;
            px<=16'hffff;
            py<=16'hffff;
            code<=0;
            pending<=0;
            port_out<=0;
        end else begin
            if(send && (!guest || (!heap_access && ext==0)))port_out<=a;
            if(retire)work<=work+1'b1;
            if(guest && emit)begin
                if(entries<510)begin
                    first<=a;
                    entries<=entries+1'b1;
                end else excess<=1;
            end
            if(present && !pending && page2==request)begin
                request<=~request;
                pending<=1;
                count<=entries[8:1];
                guest_frame<=guest;
                style<=port_out[1:0];
            end
            if(swap)begin
                pending<=0;
                if(entries[0])excess<=1;
                entries<=0;
                cost<=work+1'b1;
                work<=0;
                keys<=controls;
                px<=mx==2047 ? 16'hffff : {5'd0,mx};
                py<=my==1023 ? 16'hffff : {6'd0,my};
                code<=character;
                aux[15:8]<=point_high;
                if(character!=0)aux[7:0]<={~aux[7],character[6:0]};
                ticks<=ticks+1'b1;
            end
        end
    end

    // Pack Forge's sparse 24-bit word disk into the 22 address bits.
    // 3072 names start at 512. A local's size uses bit 14 of its ID.
    function [21:0] disk;
        input [7:0] p;
        input [15:0] i;
        begin
            if(p<32)disk={4'h2,p[4:0],i[12:0]};
            else if(p<55)disk={p[5:0]-6'd16,i};
            else if(p>=64 && p<192)disk={2'b11,p[6:0]-7'd64,i[14],i[11:0]};
            else if(p==255)disk={6'd39,i};
            else disk={6'd40+p[2:0],i};
        end
    endfunction

    // Stop only at a guest boundary or HALT. A stalled SDRAM transaction
    // is always drained before changing the meaning of a port.
    always @(posedge clk) begin
        clear_scratch<=0;
        clear_heap<=0;
        if(boot) begin
            step<=START;
            mem<=0;
            task_id<=0;
            ext<=0;
            stopped<=0;
            has_out<=0;
            compiled<=0;
            last_out<=0;
            abort_request<=0;
        end else begin
            if(cancel && ((ready && !os) || (!ready && destination!=0)))abort_request<=1;
            if(!ready)ext<=0;
            case(step)
                START: if(pass==3)begin
                    cursor<=0;
                    destination<=0;
                    step<=ZERO_RAM;
                end
                SAVE: begin
                    if(ack)begin
                        prime<=0;
                        mem<=0;
                        cursor<=cursor+1'b1;
                        if(cursor==4095)begin
                            cursor<=0;
                            step<=destination==0 ? CARTRIDGE : destination==3 ? ZERO_RAM : ERASE;
                            clear_scratch<=destination==1;
                            clear_heap<=destination==2;
                        end
                    end else if(!prime)prime<=1;
                    else if(!mem)begin
                        mem<=1;
                        writing<=1;
                        location<={10'd4,cursor[11:0]};
                        data<=ram_q;
                    end
                end
                CARTRIDGE: if(resume_os)begin
                    cursor<=0;
                    step<=FETCH;
                end
                ERASE: if(!clear_scratch && !clear_heap && pass==3)step<=ZERO_RAM;
                ZERO_RAM:begin
                    cursor<=cursor+1'b1;
                    if(cursor==4095)begin
                        cursor<=0;
                        step<=destination==0 ? SYNC : FETCH;
                    end
                end
                FETCH,RESTORE: begin
                    if(ack)begin
                        mem<=0;
                        cursor<=cursor+1'b1;
                        if(step==FETCH && &cursor)begin
                            step<=destination==0 ? RESTORE : SYNC;
                        end
                        if(step==RESTORE && cursor==4095)step<=SYNC;
                    end else if(!mem)begin
                        mem<=1;
                        writing<=0;
                        location<=step==FETCH ? source+cursor : {10'd4,cursor[11:0]};
                    end
                end
                SYNC: if(page2==request)begin
                    step<=EXEC;
                    task_id<=destination;
                end
                EXEC:begin
                    if(mem)begin
                        if(ack)begin
                            read_value<=result;
                            mem<=0;
                        end
                    end else if(launch || stop_now || load_os)begin
                        abort_request<=0;
                        cursor<=0;
                        prime<=0;
                        destination<=launch ? a[1:0] : 0;
                        step<=launch ? SAVE : FETCH;
                        stopped<=!launch && (cancel || abort_request);
                        if(launch)begin
                            last_out<=0;
                            has_out<=0;
                            if(a[1:0]==1)compiled<=0;
                        end
                    end else if(!guest || ext!=0 || heap_access)begin
                        if(retire && ir==33 && ext==2)ext<=0;
                        if(send)case(ext)
                            0: if(compiler || a[15:6]==10'h040 || heap_access)begin
                                bank<=heap_access ? {4'h3,a[3:0]} : a[7:0];
                                ext<=1;
                            end
                            1: begin
                                location<=compiler ? disk(bank,a) : {bank[5:0],a};
                                writing<=0;
                                mem<=1;
                                ext<=2;
                            end
                            2: begin
                                writing<=1;
                                mem<=1;
                                data<=a;
                                if(compiler && location==22'h270000)compiled<=a[14:0];
                                ext<=0;
                            end
                        endcase
                    end else if(send)begin
                        last_out<=a;
                        has_out<=1;
                    end
                end
            endcase
        end
    end
endmodule
