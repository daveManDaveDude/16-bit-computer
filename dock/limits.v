// At the start of each group of 40 columns make a short ordered list
// from the same geometry. Only reject a segment lying outside one edge
// at BOTH endpoints. Keep the exact ray test and hit order unchanged.
//
// For an endpoint the cross product at screen fraction u is a - u*f.
// One group spans u = (k-4)/4 ... (k-3)/4. Dropping 15 low bits from
// each product costs <8 scaled units. Truncation of the ray increments
// and the final ray vector costs <16 more. Use a 32-unit guard.
module dock_limits(input signed [31:0] a,f,input [2:0] k,input enable,
                   output left,right);
    wire signed [21:0] cross_hi=enable ? $signed(a[31:15]) : 17'sd0;
    wire signed [21:0] dot_hi=enable ? $signed(f[31:15]) : 17'sd0;
    reg signed [21:0] bias;
    always @* case(k)
        0:bias=dot_hi<<<2;
        1:bias=(dot_hi<<<1)+dot_hi;
        2:bias=dot_hi<<<1;
        3:bias=dot_hi;
        4:bias=0;
        5:bias=-dot_hi;
        6:bias=-(dot_hi<<<1);
        7:bias=-(dot_hi<<<1)-dot_hi;
    endcase
    wire signed [21:0] lo=(cross_hi<<<2)+bias;
    wire signed [21:0] hi=lo-dot_hi;
    assign left=lo < -22'sd32;
    assign right=hi > 22'sd32;
endmodule
