// Write a distinct 32-bit value at every word, read the whole chip once
// after wrapping all banks, then zero the memory for the operating system.
// Later clears discard Forge scratch (top 6 MiB) or guest heap (top 2 MiB).
module memcheck #(parameter LAST=21'h1fffff, parameter SCRATCH=21'h080000)(
    input clk, reset, clear_scratch, clear_heap,
    output reg [1:0] pass=0, output reg [20:0] position=0,
    output [3:0] lanes, output [31:0] data, input done, input [31:0] readback,
    output reg failed=0, output reg [20:0] first=0,
    output reg [31:0] observed=0, output reg [31:0] expected=0
);
    wire [31:0] pattern={position[10:0],position} ^ 32'ha53cf06d;
    assign lanes=pass==1 ? 0 : 4'hf;
    assign data=pass==0 ? pattern : 0;
    always @(posedge clk) begin
        if(reset) begin
            pass<=0; position<=0; failed<=0;
        end else if(pass==3) begin
            if(clear_scratch || clear_heap) begin
                pass<=2;
                position<=clear_heap ? 21'h180000 : SCRATCH;
            end
        end else if(done) begin
            if(pass==1 && !failed && readback!=pattern) begin
                failed<=1;
                first<=position;
                observed<=readback;
                expected<=pattern;
            end
            position<=position+1'b1;
            if(position==LAST) begin
                position<=0;
                pass<=pass+1'b1;
            end
        end
    end
endmodule
