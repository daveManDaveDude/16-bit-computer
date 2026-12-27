// Positive H/V sync, 74.25 MHz, CEA 720p60. Coordinates denote *current* pixel.
module raster(input clk, input reset, output reg [10:0] x, output reg [9:0] y,
              output de, output hs, output vs, output blank_start);
    assign de = x < 1280 && y < 720;
    assign hs = x >= 1390 && x < 1430;
    assign vs = y >= 725 && y < 730;
    assign blank_start = x == 0 && y == 720;
    always @(posedge clk) begin
        if (reset) begin
            x <= 0;
            y <= 720;
        end else if (x == 1649) begin
            x <= 0;
            y <= y == 749 ? 0 : y + 1'b1;
        end else x <= x + 1'b1;
    end
endmodule

// First reduce transitions with a prefix XOR (or its alternating complement).
// Then select polarity using the signed running disparity. LSB is sent first.
module tmds(input clk, input [7:0] data, input de, input [1:0] control,
            output reg [9:0] symbol);
    function [3:0] pop;
        input [7:0] byte_in;
        integer i;
        begin
            pop = 0;
            for (i=0; i<8; i=i+1) pop = pop + byte_in[i];
        end
    endfunction

    wire [3:0] weight = pop(data);
    wire invert = weight > 4 || (weight == 4 && !data[0]);
    wire [7:0] prefix;
    genvar i;
    generate
        for (i=0; i<8; i=i+1) begin : encode
            assign prefix[i] = ^data[i:0] ^ (i%2 == 1 && invert);
        end
    endgenerate
    reg [8:0] code, q;
    reg [1:0] ctrl1, ctrl2;
    reg active1 = 0, active2 = 0;
    reg signed [4:0] balance;
    reg signed [5:0] disparity = 0;
    wire flip = (disparity == 0 || balance == 0) ? !q[8] :
                (disparity[5] == balance[4]);
    always @(posedge clk) begin
        code <= {~invert, prefix};
        ctrl1 <= control;
        active1 <= de;
        q <= code;
        ctrl2 <= ctrl1;
        active2 <= active1;
        // Count in pairs of bits, including the two polarity indicators below.
        balance <= $signed({1'b0, pop(code[7:0])}) - 5'sd4;
        if (!active2) begin
            disparity <= 0;
            case (ctrl2)
                0: symbol <= 10'b1101010100;
                1: symbol <= 10'b0010101011;
                2: symbol <= 10'b0101010100;
                3: symbol <= 10'b1010101011;
            endcase
        end else if (flip) begin
            symbol <= {1'b1, q[8], ~q[7:0]};
            disparity <= disparity - balance + (q[8] ? 6'sd1 : 6'sd0);
        end else begin
            symbol <= {1'b0, q};
            disparity <= disparity + balance - (q[8] ? 6'sd0 : 6'sd1);
        end
    end
endmodule
