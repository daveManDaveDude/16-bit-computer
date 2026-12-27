// Terminate the circuit at the serializer inputs. The test never reads
// either of these pad outputs. Analog behaviour is outside this test.
module OSER10(input PCLK,FCLK,RESET,D0,D1,D2,D3,D4,D5,D6,D7,D8,D9,output Q);
    wire [9:0] parallel={D9,D8,D7,D6,D5,D4,D3,D2,D1,D0};
    assign Q=1'b0;
endmodule
module TLVDS_OBUF(input I,output O,OB);
    assign O=I;
    assign OB=~I;
endmodule
