// Keep the original Vesper stereo synthesizer and D16 PCM mixer. The
// waveform mixer produces multiples of 64, so bit zero on the held word
// can distinguish PCM from a Beacon effect without losing any amplitude.
// The synthesizer's ready pulse clocks BOTH paths into the HDMI packet.
module effects(input clk,reset,trigger,input [15:0] data,input sample,
               output ready,output [15:0] left,right);
    wire [15:0] synth_l,synth_r;
    vesper_effects voices(clk,reset,trigger && !data[0],{12'd0,data[4:1]},sample,
                          ready,synth_l,synth_r);
    reg [15:0] pending=0,selected=0;
    always @(posedge clk)begin
        if(reset || data==0)pending<=0;
        else if(trigger)pending<=data;
        if(sample)selected<=pending;
    end
    assign left=selected[0] ? {selected[15:1],1'b0} : synth_l;
    assign right=selected[0] ? {selected[15:1],1'b0} : synth_r;
endmodule
