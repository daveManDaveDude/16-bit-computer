// SDR model for the on-package x32, four-bank, 2048-row, 256-column part.
// Only the controller's one-word burst mode is legal. Sample pins on SDR
// rising edges, independently of the request and acknowledgement wires.
module sdr_chip #(parameter POWERUP=8192, parameter DEADLINE=330)(
    input clk,cke,cs,ras,cas,we, input [10:0] address, input [1:0] bank,
    input [3:0] dqm, inout [31:0] dq
);
    localparam NOP=7,PRE=2,ACT=3,RD=5,WR=4,REF=1,MRS=0;
    wire [2:0] cmd={ras,cas,we};
    reg [31:0] words[0:2097151];
    reg [10:0] row[0:3];
    reg [3:0] open=0;
    reg [2:0] pipe=0;
    reg [31:0] first,second,reply;
    reg initialised=0,charged=0;
    // A complete cartridge run spans more than 15 billion SDRAM clocks.
    // A signed 32-bit cycle count would re-enter the power-up window.
    reg [63:0] ticks=0,stamp=0;
    integer refreshes=0,writes=0,reads=0,i;
    wire [20:0] pos={bank,row[bank],address[7:0]};
    assign dq=pipe[2] ? reply : 32'bz;
    always @(posedge clk)begin
        ticks<=ticks+1;
        pipe<={pipe[1:0],cmd==RD};
        second<=first;
        reply<=second;
        if(!cke || cs)$fatal(1,"SDR unexpectedly deselected");
        if((ticks<POWERUP || (initialised && ticks-stamp<3)) && cmd!=NOP)
            $fatal(1,"SDR command too soon, cycle %d",ticks);
        if(!initialised && cmd!=NOP && cmd!=PRE && cmd!=MRS && cmd!=REF)
            $fatal(1,"Read/write before mode set");
        if(initialised && ticks-stamp>DEADLINE)
            $fatal(1,"SDR refresh overdue at cycle %d",ticks);
        case(cmd)
            NOP:;
            PRE:begin
                if(!address[10])$fatal(1,"All-bank precharge required");
                charged<=1;open<=0;
            end
            REF:begin
                if(open!=0 || !charged || (refreshes>0 && ticks-stamp<3))
                    $fatal(1,"SDR refresh ordering");
                refreshes<=refreshes+1;stamp<=ticks;
            end
            MRS:begin
                if(refreshes!=8 || bank!=0 || address!=11'h020 || ticks-stamp<3)
                    $fatal(1,"Expected BL1 sequential CAS2 after eight refreshes");
                initialised<=1;stamp<=ticks;
            end
            ACT:begin
                if(open[bank])$fatal(1,"Two open rows in bank");
                row[bank]<=address;
                open[bank]<=1;
            end
            RD,WR: begin
                if(!open[bank] || address[10:8]!=4)$fatal(1,"Bad column or auto-precharge");
                open[bank]<=0;
                if(cmd==WR)begin
                    if(pipe!=0 || dqm==15 || (^dq)===1'bx)$fatal(1,"Bad SDR bus turn");
                    for(i=0;i<4;i=i+1)if(!dqm[i])words[pos][i*8+:8]<=dq[i*8+:8];
                    writes<=writes+1;
                end else begin
                    if(dqm!=0)$fatal(1,"Masked read");
                    first<=words[pos];
                    reads<=reads+1;
                end
            end
            default:$fatal(1,"Unexpected SDR command");
        endcase
    end
endmodule
