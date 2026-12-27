// Exercise the production top-level input wiring, G16 and compiled OS. The
// video consumer acknowledges each SHOW after a complete UART transmission.
// Video encoding and timing are covered separately by the scanout receiver.
module video_clocks(input osc,output pixel,fast,locked,reset);
    assign pixel=0;
    assign fast=0;
    assign locked=1;
    assign reset=0;
endmodule

module video_link(input clk,fast,reset,input [23:0] rgb,input de,hs,vs,
                  input [10:0] col,input [9:0] row,input osc,clear,fire,
                  input [15:0] data,input strobe,input [15:0] control,
                  output [11:0] meter,output [3:0] vp,vn);
    assign meter=0;
endmodule

module display(input sys,write,input [8:0] addr,input [31:0] data,input request,
               input [7:0] count,input [1:0] mode,input clk,reset,input [10:0] x,
               input [9:0] y,input de,hs,vs,blank,output reg page=0,output overrun,
               output [23:0] rgb,output active,ho,vo,output [15:0] picture,refresh);
    assign overrun=0;
    reg [31:0] objects[0:255];
    always @(posedge sys) if(write) objects[addr[7:0]]<=data;
endmodule

module desk_system_tb;
    reg osc=0,rx=1;
    always #1 osc=!osc;
    top dut(.osc(osc),.key(2'b00),.rx(rx));
    integer fd,n,i,k,frames,size,task_addr,result_addr,fault_addr;
    reg [15:0] keys,aux,cost,port,app,result,fault;
    reg [31:0] object;
    reg [7:0] octet;
    integer count;
    initial begin
        #24000000;
        $fatal(1,"Serial desktop timed out at frame %0d",dut.ticks);
    end
    initial begin
        fd=$fopen("build/desk-system.txt","r");
        if(!fd || $fscanf(fd,"%d %d %d %d",frames,task_addr,result_addr,fault_addr)!=4)
            $fatal(1,"Missing serial desktop vectors");
        for(n=1;n<=frames;n=n+1)begin
            while(dut.page===dut.request) @(negedge osc);
            if($fscanf(fd,"%h %h %h %h %h %h %h %d %d",
                       keys,aux,cost,port,app,result,fault,count,size)!=9)
                $fatal(1,"Missing frame %0d",n);
            if(dut.objects!==count || dut.port_out!==port || dut.flags[15:13]!==0)
                $fatal(1,"Display or status mismatch on frame %0d",n);
            for(i=0;i<count;i=i+1)begin
                if($fscanf(fd,"%h",object)!=1 || dut.vdp.objects[i]!==object)
                    $fatal(1,"Display mismatch frame %0d object %0d",n,i);
            end
            if(dut.system_bus.ram[task_addr]!==app || dut.system_bus.ram[result_addr]!==result
               || dut.system_bus.ram[fault_addr]!==fault)
                $fatal(1,"Glimmer state mismatch on frame %0d",n);
            // No direct character or key injection. 27 MHz / 115200 = 234.375.
            repeat(size)begin
                if($fscanf(fd,"%h",octet)!=1) $fatal(1,"Missing UART byte");
                rx=0; repeat(234) @(negedge osc);
                for(k=0;k<8;k=k+1)begin
                    rx=octet[k]; repeat(234) @(negedge osc);
                end
                rx=1; repeat(234) @(negedge osc);
            end
            dut.vdp.page=dut.request;
            while(dut.ticks!=n) @(negedge osc);
            if(dut.reports!==n || dut.dropped!==0 || dut.keys!==keys
               || {dut.point_hi,dut.ascii}!==aux || dut.frame_cost!==cost)
                $fatal(1,"Input mismatch frame %0d KEYS %h INPUT %h",n,dut.keys,{dut.point_hi,dut.ascii});
        end
        $display("PASS UART to Orbit, %0d frames, BASIC result %0d",frames,result);
        $finish;
    end
endmodule
