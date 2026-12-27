// The only device primitives in the video link are clocking and the I/O PHY.
module video_clocks(input osc, output pixel_clk, output fast_clk,
                    output locked, output reset);
    rPLL #(.FCLKIN("27.0"), .IDIV_SEL(3), .FBDIV_SEL(54), .ODIV_SEL(2))
        pll(.CLKIN(osc), .CLKOUT(fast_clk), .LOCK(locked),
            .RESET(1'b0), .RESET_P(1'b0), .CLKFB(1'b0),
            .FBDSEL(6'd0), .IDSEL(6'd0), .ODSEL(6'd0),
            .PSDA(4'd0), .DUTYDA(4'd0), .FDLY(4'd0));
    CLKDIV #(.DIV_MODE("5")) divider(.HCLKIN(fast_clk), .RESETN(locked),
                                      .CALIB(1'b0), .CLKOUT(pixel_clk));
    reg [3:0] startup = 0;
    always @(posedge pixel_clk or negedge locked)
        if (!locked) startup <= 0;
        else startup <= {startup[2:0], 1'b1};
    assign reset = !startup[3];
endmodule

module video_link(input clk, input fast_clk, input reset, input [23:0] rgb,
                  input de, input hs, input vs,
`ifdef GENESIS_AUDIO
                  input [10:0] col, input [9:0] row, input osc, input clear,
                  input fire, input [15:0] data, input strobe, input [15:0] control, output [11:0] meter,
`endif
                  output [3:0] video_p, output [3:0] video_n);
    wire [39:0] symbols;
    wire [3:0] serial;
    assign symbols[39:30] = 10'b1111100000;
`ifdef GENESIS_AUDIO
    // A flash boot has no PC to issue AD8E. Start in the same held mode.
    av_link #(.START_MODE(8'h8e)) link(clk,reset,col,row,rgb,de,hs,vs,osc,clear,fire,data,strobe,control,symbols[29:0],meter);
`else
    tmds blue(clk, rgb[7:0], de, {vs,hs}, symbols[9:0]);
    tmds green(clk, rgb[15:8], de, 2'b00, symbols[19:10]);
    tmds red(clk, rgb[23:16], de, 2'b00, symbols[29:20]);
`endif
`ifdef GENESIS_AUDIO
    // Hold the four serializers in reset together. Release from a
    // dedicated register on the opposite edge of the parallel clock.
    reg [3:0] hold_tx=4'hf;
    always @(negedge clk) hold_tx <= {hold_tx[2:0],reset};
`endif
    genvar n;
    generate
        for (n=0; n<4; n=n+1) begin : lane
            wire [9:0] bits = symbols[n*10 +: 10];
`ifdef GENESIS_AUDIO
            OSER10 ser(.PCLK(clk), .FCLK(fast_clk), .RESET(hold_tx[3]), .Q(serial[n]),
`else
            OSER10 ser(.PCLK(clk), .FCLK(fast_clk), .RESET(reset), .Q(serial[n]),
`endif
                       .D0(bits[0]), .D1(bits[1]), .D2(bits[2]), .D3(bits[3]),
                       .D4(bits[4]), .D5(bits[5]), .D6(bits[6]), .D7(bits[7]),
                       .D8(bits[8]), .D9(bits[9]));
            TLVDS_OBUF outbuf(.I(serial[n]), .O(video_p[n]), .OB(video_n[n]));
        end
    endgenerate
endmodule
