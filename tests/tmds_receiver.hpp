// Invert payload polarity, recover data from adjacent differences and
// validate DC bias. The table is indexed by incoming half-disparity + 4
// and the received ten-bit word. It contains no transmitter implementation.
struct Decoded { int data=-1, next=0; };
static Decoded decoder[9][1024];
static constexpr unsigned control[]={0x354,0x0ab,0x154,0x2ab};
static void prepare() {
    for (int b=-4;b<=4;b++) for (unsigned s=0;s<1024;s++) {
        if (s==control[0]||s==control[1]||s==control[2]||s==control[3]) continue;
        const unsigned prefix=(s&255)^((s&512)?255:0);
        if (__builtin_popcount((prefix^(prefix>>1))&127)>3) continue;
        const int delta=__builtin_popcount(s&255)-4;
        if ((b==0 || delta==0) ? (s>>8!=1 && s>>8!=2) : (b*delta>=0)) continue;
        const int next=b+__builtin_popcount(s)-5;
        if (next < -4 || next > 4) continue;
        const int recovered=(prefix^((prefix<<1)&255)^((s&256)?0:254));
        decoder[b+4][s]={recovered,next+4};
    }
}
static int decode(unsigned word,int &bias) {
    const Decoded &out=decoder[bias][word];
    if (out.data<0) fail("TMDS data or polarity",word);
    bias=out.next;
    return out.data;
}
static void receive(unsigned word,int &bias,int expected) {
    if (decode(word,bias)!=expected) fail("TMDS data or polarity",word,expected);
}
