// Four interruptible voices. The G16 SFX word carries channel and sample
// number. All addresses in the sound table are byte pointers.
module d16_pcm(
    input clk,reset,fire, input [15:0] sound,
    output req, output [20:0] address, input ack, input [31:0] q,
    output reg valid, output reg signed [15:0] pcm
);
    localparam WAIT=0, PICK=1, BASE=2, LENGTH=3, GET=4, NEXT=5;
    reg [2:0] state;
    reg [1:0] slot;
    reg [22:0] ptr[0:3];
    reg [15:0] length[0:3];
    reg [5:0] request[0:3],id;
    reg [3:0] pending;
    reg [21:0] phase;
    reg signed [15:0] acc;
    wire [22:0] pos=ptr[slot];
    wire [7:0] sample_byte=q[pos[1:0]*8+:8];
    wire signed [7:0] sample=sample_byte^8'h80;
    assign req=state==BASE || state==LENGTH || state==GET;
    assign address=state==GET ? pos[22:2] : 21'h3000+{id,state==LENGTH};
    integer i;
    always @(posedge clk)begin
        valid<=0;
        if(reset)begin
            phase<=0;
            pending<=0;
            state<=WAIT;
            pcm<=0;
            for(i=0;i<4;i=i+1)length[i]<=0;
        end else begin
            // 11025 / 27000000 = 49 / 120000.
            phase<=phase+49;
            case(state)
                WAIT:if(phase>=120000)begin
                    phase<=phase+49-120000;
                    slot<=0;
                    acc<=0;
                    state<=PICK;
                end
                PICK:if(pending[slot])begin
                    pending[slot]<=0;
                    id<=request[slot];
                    state<=BASE;
                end else state<=length[slot]!=0 ? GET : NEXT;
                BASE:if(ack)begin ptr[slot]<=q[22:0];state<=LENGTH;end
                LENGTH:if(ack)begin length[slot]<=q[15:0];state<=q[15:0]!=0 ? GET : NEXT;end
                GET:if(ack)begin
                    acc<=acc+(sample<<<6);
                    ptr[slot]<=pos+1'b1;
                    length[slot]<=length[slot]-1'b1;
                    state<=NEXT;
                end
                NEXT:if(slot==3)begin
                    pcm<=acc;
                    valid<=1;
                    state<=WAIT;
                end else begin slot<=slot+1'b1;state<=PICK;end
            endcase
            if(fire)begin
                pending[sound[9:8]]<=1;
                request[sound[9:8]]<=sound[5:0];
            end
        end
    end
endmodule

// The existing audio packetiser takes one signed stereo pair at 48 kHz.
// Carry a held PCM sample across the clock boundary and repeat as needed.
module effects_bridge(input osc,clear,fire, input [15:0] data,
    input clk,reset, output trigger, output [15:0] command, output quiet);
    reg [3:0] sync=0;
    reg [1:0] mute=3;
    reg toggle=0;
    reg [15:0] hold_value=0,a,b;
    always @(posedge osc)if(fire)begin
        hold_value<=data;
        toggle<=!toggle;
    end
    always @(posedge clk)begin
        sync<={sync[2:0],toggle};
        a<=hold_value;
        b<=a;
        mute<={mute[0],clear};
    end
    assign trigger=sync[3]!=sync[2];
    assign command=b;
    assign quiet=reset || mute[1];
endmodule

module effects(input clk,reset,trigger, input [15:0] data, input sample,
    output reg ready, output reg signed [15:0] left,right);
    reg [15:0] hold_value;
    always @(posedge clk)begin
        if(reset)begin hold_value<=0;left<=0;right<=0;ready<=0;end
        else begin
            if(trigger)hold_value<=data;
            ready<=sample;
            if(sample)begin left<=hold_value;right<=hold_value;end
        end
    end
endmodule
