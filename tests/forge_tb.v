// Run an actual Forge compiler ROM on the unmodified G16. No expected result
// or precomputed CPU trace is present. Only the source disk and ROM are inputs.
module forge_tb;
    reg clk=0, reset=1;
    always #1 clk = !clk;
    reg [15:0] rom [0:16383], ram [0:4095];
    reg [15:0] rom_q, ram_q, aux=0;
    wire [15:0] ir, a;
    wire [13:0] pc, rom_addr;
    wire [11:0] ram_addr;
    wire [4:0] sp, rp;
    wire halted, store, send, retire;
`ifndef USE_WORKSHOP
    g16 cpu(.clk(clk),.reset(reset),.enable(1'b1),.rom_addr(rom_addr),.rom_q(rom_q),
        .ram_addr(ram_addr),.ram_q(ram_q),.store(store),.keys(16'b0),.ticks(16'b0),.aux(aux),
        .accepted(1'b1),.send(send),.pc(pc),.a(a),.sp(sp),.rp(rp),.halted(halted),.ir(ir),.retire(retire));
`endif

    // A 24-bit word address, backed by 256-word sectors allocated on demand.
    // Sector 0 is a permanently blank read-only page for unwritten locations.
    reg [11:0] lookup [0:65535];
    reg [15:0] media [0:1048575];
    integer sectors=0;
    function automatic [15:0] fetch(input [23:0] addr);
        fetch=media[{lookup[addr[23:8]],addr[7:0]}];
    endfunction
    task automatic record(input [23:0] addr, input [15:0] data);
        integer j;
        begin
            if (lookup[addr[23:8]]==0) begin
                sectors=sectors+1;
                if (sectors>=4096) $fatal(1,"Out of test sectors");
                lookup[addr[23:8]]=sectors;
                for (j=0;j<256;j=j+1) media[sectors*256+j]=0;
            end
            media[{lookup[addr[23:8]],addr[7:0]}]=data;
        end
    endtask

    integer i, f, fields, count=0, state=0;
    reg [23:0] addr;
    reg [15:0] word_in;
    reg [7:0] page;
    reg [15:0] length;
    initial begin
        $readmemh("build/forge-rtl.hex",rom);
        for(i=0;i<4096;i=i+1) ram[i]=0;
        for(i=0;i<65536;i=i+1) lookup[i]=0;
        for(i=0;i<256;i=i+1) media[i]=0;
        f=$fopen("build/forge-rtl.in","r");
        if (!f) $fatal(1,"Source disk is missing");
        while (!$feof(f)) begin
            fields=$fscanf(f,"%h %h\n",addr,word_in);
            if (fields!=2 || addr[23:16]>=32) $fatal(1,"Bad source disk");
            record(addr,word_in);
        end
        $fclose(f);
        repeat(2) @(negedge clk);
        reset=0;
        // Also bound runaway execution if an unknown value reaches control.
        fork
            begin
                #600000064;
                $fatal(1,"Compiler timeout, PC %h",pc);
            end
            begin
                wait(halted);
                @(negedge clk);
                if (state!=0 || sp!==0 || rp!==0)
                    $fatal(1,"Unbalanced compiler state, PC %h SP %d RP %d",pc,sp,rp);
                if (fetch(24'hff0002)!==0)
                    $fatal(1,"Forge diagnostic %d in file %d line %d",
                           fetch(24'hff0002),fetch(24'hff0003),fetch(24'hff0004));
                length=fetch(24'hff0000);
                if (!length || length>16384) $fatal(1,"Invalid image size");
                f=$fopen("build/forge-rtl.out","w");
                if (!f) $fatal(1,"Unable to create ROM");
                $fdisplay(f,"%0d %0d %0d %0d",count,fetch(24'hff0001),fetch(24'hff0005),fetch(24'hff0008));
                for(i=0;i<length;i=i+1) $fdisplay(f,"%04x",fetch(24'hc80000+i));
                $fclose(f);
                $display("RTL produced %0d words in %0d instructions using %0d sectors",length,count,sectors);
                $finish;
            end
        join
    end
`ifdef USE_WORKSHOP
    `include "tests/workshop_tb.vh"
`else
    always @(posedge clk) begin
        rom_q <= rom[rom_addr];
        ram_q <= ram[ram_addr];
        if (store) ram[ram_addr] <= a;
        if (retire) begin
            count=count+1;
            if (^ir===1'bx || ^a===1'bx) $fatal(1,"Unknown word at %h",pc);
            if (send) begin
                case(state)
                    0: begin
                        if (a>255) $fatal(1,"Page overflow");
                        page=a[7:0];
                        state=1;
                    end
                    1: begin
                        addr={page,a};
                        aux <= fetch(addr);
                        state=2;
                    end
                    2: begin
                        if (page<32) $fatal(1,"Writing a source page");
                        record(addr,a);
                        state=0;
                    end
                endcase
            end else if (ir==33) begin
                if (state!=2) $fatal(1,"Read with no address");
                state=0;
            end
        end
    end
`endif
endmodule
