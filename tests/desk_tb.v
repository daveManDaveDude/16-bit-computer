// Feed the original UART at its board divisor. The sender is deliberately
// slightly slower. No backchannel and no writes into decoder state.
module desk_tb;
    reg osc=0,rx=1,swap=0,typing=0,reset=1;
    always #1 osc=!osc;
    wire [7:0] data,high;
    wire [6:0] code;
    wire valid,character;
    wire [15:0] controls,accepted,rejected;
    wire [4:0] queued;
    uart uart0(osc,rx,,data,valid,8'd0,1'b0,);
    desk_input #(.TIMEOUT(90000)) dut(osc,reset,valid,data,typing,swap,
        controls,high,character,code,accepted,rejected,queued);
    reg [7:0] stream[0:4095];
    integer size,i,j;
    task serial;
        input [7:0] value;
        integer k;
        begin
            rx=0; repeat(236) @(negedge osc);
            for(k=0;k<8;k=k+1)begin
                rx=value[k]; repeat(236) @(negedge osc);
            end
            rx=1; repeat(236) @(negedge osc);
        end
    endtask
    task packet;
        integer n;
        begin
            n=stream[i]; i=i+1;
            if (n<1 || i+n>size) $fatal(1,"bad input vector");
            repeat(n) begin serial(stream[i]); i=i+1; end
        end
    endtask
    task take;
        input [7:0] wanted;
        begin
            swap=1;
            #1;
            if(character!==(wanted!=0) || (character && code!==wanted[6:0]))
                $fatal(1,"FIFO expected %d got %d valid %d",wanted,code,character);
            @(negedge osc);
            swap=0;
        end
    endtask
    initial begin
        if(!$value$plusargs("N=%d",size))$fatal(1,"missing input size");
        $readmemh("build/reports.hex",stream,0,size-1);
        i=0;
        repeat(7) @(negedge osc);
        reset=0;
        packet();
        if(controls!==16'hc083 || accepted!==1 || rejected!==0 || queued!==0)
            $fatal(1,"bad game mask or escaped x %h",controls);
        take(0);
        if(high!==8'hdb)$fatal(1,"missing escaped high byte");
        typing=1;
        @(negedge osc);
        if(controls!==16'hc081)$fatal(1,"typing steered the ship");
        packet();
        if(high!==8'hdb || controls!==16'h0000)$fatal(1,"torn address");
        take(65);
        if(high!==8'he1)$fatal(1,"last pixel");
        for(j=0;j<7;j=j+1)packet();
        if(accepted!==2 || rejected!==7 || queued!==0)
            $fatal(1,"bad malformed packet accounting %d %d",accepted,rejected);
        repeat(17) packet();
        if(queued!==16 || rejected!==8)$fatal(1,"overflow");
        for(j=0;j<16;j=j+1)take(48+j);
        take(0);
        if(controls!==16'h0120)$fatal(1,"first pixel and escape");
        packet();
        if(queued!==1)$fatal(1,"typing not queued");
        typing=0;
        repeat(4) @(negedge osc);
        if(queued!==0)$fatal(1,"stale character across app transition");
        repeat(90500) @(negedge osc);
        if(controls!==0)$fatal(1,"stuck key on disconnect");
        take(0);
        if(high!==0)$fatal(1,"stale pointer");
        packet();
        if(controls!==16'h0104 || i!=size)$fatal(1,"did not resynchronise");
        reset=1;
        repeat(4) @(negedge osc);
        if(controls!==0 || accepted!==0 || rejected!==0)$fatal(1,"reset");
        $display("PASS USB serial report framing, CRC, timeout, rollover and text FIFO");
        $finish;
    end
endmodule
