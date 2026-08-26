// -----------------------------------------------------------------------------
// DUT #2 : deliberately DIFFERENT from DUT #1, so that running the same VIP
// against both is a real test of reusability rather than a restatement.
//
// Differences on purpose:
//   * 8-bit words, not 16 or 32
//   * pure shift-through echo with a one-word delay, no register file
//   * a configurable bit order, so LSB-first traffic is exercised
//   * no command encoding at all, so nothing about DUT #1's protocol can have
//     leaked into the VIP
// -----------------------------------------------------------------------------
`default_nettype none
module spi_slave_loopback #(
    parameter int WORD_W   = 8,
    parameter bit CPOL     = 1'b0,
    parameter bit CPHA     = 1'b0,
    parameter bit LSBFIRST = 1'b0
) (
    input  wire  rst_n,
    input  wire  sclk,
    input  wire  cs_n,
    input  wire  mosi,
    output wire  miso
);
    localparam int CW = $clog2(WORD_W);
    localparam bit SAMP_RISE = (CPOL == CPHA);

    wire samp_clk    = SAMP_RISE ? sclk : ~sclk;
    wire frame_rst_n = rst_n & ~cs_n;

    logic [WORD_W-1:0] shreg_in, shreg_out, echo_q;
    logic [CW-1:0]     bitcnt;
    logic              started, load_resp;

    assign miso = cs_n ? 1'bz : (LSBFIRST ? shreg_out[0] : shreg_out[WORD_W-1]);

    wire [WORD_W-1:0] word_now = LSBFIRST ? {mosi, shreg_in[WORD_W-1:1]}
                                          : {shreg_in[WORD_W-2:0], mosi};
    wire word_done = (bitcnt == CW'(WORD_W - 1));

    always @(posedge samp_clk or negedge frame_rst_n) begin
        if (!frame_rst_n) begin
            shreg_in <= '0; bitcnt <= '0; started <= 1'b0;
            load_resp <= 1'b1; echo_q <= '0;
        end else begin
            shreg_in  <= word_now;
            started   <= 1'b1;
            load_resp <= word_done;
            bitcnt    <= word_done ? CW'(0) : (bitcnt + CW'(1));
            if (word_done) echo_q <= word_now;
        end
    end

    always @(negedge samp_clk or negedge frame_rst_n) begin
        if (!frame_rst_n)   shreg_out <= '0;
        else if (load_resp) shreg_out <= echo_q;
        else if (started)   shreg_out <= LSBFIRST ? {1'b0, shreg_out[WORD_W-1:1]}
                                                  : {shreg_out[WORD_W-2:0], 1'b0};
    end

    wire _unused = &{1'b0, shreg_in[WORD_W-1], shreg_in[0]};
endmodule
`default_nettype wire
