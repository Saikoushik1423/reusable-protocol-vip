// -----------------------------------------------------------------------------
// DUT #1 : SPI slave with a small register file. Supports all four CPOL/CPHA
// modes, because a DUT that only worked in mode 0 would not prove much about a
// VIP that claims to support four.
//
// Protocol - each CS-active period carries one or more WORD_W-bit words:
//     word[W-1]        1 = write, 0 = read
//     word[W-2 -: AW]  register address
//     word[7:0]        write data (ignored on a read)
// MISO during word N returns the RESULT of word N-1 (a classic pipelined SPI
// register interface):
//     previous was a read   -> {..., regs[addr]}
//     previous was a write  -> {8'hA5, data}      (echo tag)
//     first word of a burst -> 0
//
// Mode handling: the sampling edge of SCLK is the rising edge when CPOL == CPHA
// and the falling edge otherwise, so one internal clock polarity covers all four
// modes without duplicating the datapath.
//
// CS is the FRAME RESET. With CS inactive there are no SCLK edges at all, so any
// framing state that could only be cleared inside a clocked branch would never
// be cleared - the next burst would inherit the previous one's bit count and
// pending response. Making CS part of the asynchronous reset is both correct and
// what a real slave does.
// -----------------------------------------------------------------------------
`default_nettype none
module spi_slave_regs #(
    parameter int WORD_W = 16,
    parameter bit CPOL   = 1'b0,
    parameter bit CPHA   = 1'b0,
    parameter int NREG   = 8
) (
    input  wire  rst_n,
    input  wire  sclk,
    input  wire  cs_n,
    input  wire  mosi,
    output wire  miso
);
    localparam int AW = $clog2(NREG);
    localparam int CW = $clog2(WORD_W);
    localparam bit SAMP_RISE = (CPOL == CPHA);

    wire samp_clk    = SAMP_RISE ? sclk : ~sclk;
    wire frame_rst_n = rst_n & ~cs_n;          // CS inactive holds framing in reset

    logic [WORD_W-1:0] shreg_in, shreg_out, resp_q;
    logic [CW-1:0]     bitcnt;
    logic              started, load_resp;
    logic [7:0]        regs [NREG];

    assign miso = cs_n ? 1'bz : shreg_out[WORD_W-1];

    wire [WORD_W-1:0] word_now = {shreg_in[WORD_W-2:0], mosi};
    wire              w_is_wr  = word_now[WORD_W-1];
    wire [AW-1:0]     w_addr   = word_now[WORD_W-2 -: AW];
    wire [7:0]        w_data   = word_now[7:0];
    wire              word_done = (bitcnt == CW'(WORD_W - 1));

    // ---- framing and shift-in, reset by CS ----
    always @(posedge samp_clk or negedge frame_rst_n) begin
        if (!frame_rst_n) begin
            shreg_in  <= '0;
            bitcnt    <= '0;
            started   <= 1'b0;
            load_resp <= 1'b1;              // present a zero response first
            resp_q    <= '0;
        end else begin
            shreg_in  <= word_now;
            started   <= 1'b1;
            load_resp <= word_done;
            bitcnt    <= word_done ? CW'(0) : (bitcnt + CW'(1));
            if (word_done)
                resp_q <= w_is_wr ? {8'hA5, w_data}
                                  : {{(WORD_W-8){1'b0}}, regs[w_addr]};
        end
    end

    // ---- the register file survives CS, so it is reset by rst_n only ----
    integer i;
    always @(posedge samp_clk or negedge rst_n) begin
        if (!rst_n)
            for (i = 0; i < NREG; i = i + 1) regs[i] <= 8'h00;
        else if (!cs_n && word_done && w_is_wr)
            regs[w_addr] <= w_data;
    end

    // ---- shifting edge: present the next MISO bit ----
    // `started` holds off the very first shift so bit WORD_W-1 survives until it
    // has actually been sampled - the difference between CPHA=0 and CPHA=1 both
    // working and only one of them working.
    always @(negedge samp_clk or negedge frame_rst_n) begin
        if (!frame_rst_n)        shreg_out <= '0;
        else if (load_resp)      shreg_out <= resp_q;
        else if (started)        shreg_out <= {shreg_out[WORD_W-2:0], 1'b0};
    end

    wire _unused = &{1'b0, shreg_in[WORD_W-1]};
endmodule
`default_nettype wire
