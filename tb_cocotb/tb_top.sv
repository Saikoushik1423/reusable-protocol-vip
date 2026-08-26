// Testbench top for the SPI VIP.
//
// Seven independent SPI buses, one per DUT CONFIGURATION, because mode, word
// size and bit order are all elaboration parameters. Instantiating them all at
// once means a single simulation covers every configuration the VIP claims to
// support - and every one is driven by the same unmodified VIP.
//
// A weak pulldown on each MISO makes 'not driven' observable, which the
// checker's MISO rule needs.
`default_nettype none
`timescale 1ns/1ps
module tb_top (
    input  wire rst_n,
    input  wire sclk_d1m0, cs_n_d1m0, mosi_d1m0, output wire miso_d1m0,
    input  wire sclk_d1m1, cs_n_d1m1, mosi_d1m1, output wire miso_d1m1,
    input  wire sclk_d1m2, cs_n_d1m2, mosi_d1m2, output wire miso_d1m2,
    input  wire sclk_d1m3, cs_n_d1m3, mosi_d1m3, output wire miso_d1m3,
    input  wire sclk_d1w32, cs_n_d1w32, mosi_d1w32, output wire miso_d1w32,
    input  wire sclk_d2, cs_n_d2, mosi_d2, output wire miso_d2,
    input  wire sclk_d2lsb, cs_n_d2lsb, mosi_d2lsb, output wire miso_d2lsb
);
    pulldown (miso_d1m0);
    pulldown (miso_d1m1);
    pulldown (miso_d1m2);
    pulldown (miso_d1m3);
    pulldown (miso_d1w32);
    pulldown (miso_d2);
    pulldown (miso_d2lsb);

    spi_slave_regs #(.WORD_W(16), .CPOL(0), .CPHA(0))
      u_d1m0 (.rst_n(rst_n), .sclk(sclk_d1m0), .cs_n(cs_n_d1m0),
             .mosi(mosi_d1m0), .miso(miso_d1m0));
    spi_slave_regs #(.WORD_W(16), .CPOL(0), .CPHA(1))
      u_d1m1 (.rst_n(rst_n), .sclk(sclk_d1m1), .cs_n(cs_n_d1m1),
             .mosi(mosi_d1m1), .miso(miso_d1m1));
    spi_slave_regs #(.WORD_W(16), .CPOL(1), .CPHA(0))
      u_d1m2 (.rst_n(rst_n), .sclk(sclk_d1m2), .cs_n(cs_n_d1m2),
             .mosi(mosi_d1m2), .miso(miso_d1m2));
    spi_slave_regs #(.WORD_W(16), .CPOL(1), .CPHA(1))
      u_d1m3 (.rst_n(rst_n), .sclk(sclk_d1m3), .cs_n(cs_n_d1m3),
             .mosi(mosi_d1m3), .miso(miso_d1m3));
    spi_slave_regs #(.WORD_W(32), .CPOL(0), .CPHA(0))
      u_d1w32 (.rst_n(rst_n), .sclk(sclk_d1w32), .cs_n(cs_n_d1w32),
             .mosi(mosi_d1w32), .miso(miso_d1w32));
    spi_slave_loopback #(.WORD_W(8), .CPOL(0), .CPHA(0), .LSBFIRST(0))
      u_d2 (.rst_n(rst_n), .sclk(sclk_d2), .cs_n(cs_n_d2),
             .mosi(mosi_d2), .miso(miso_d2));
    spi_slave_loopback #(.WORD_W(8), .CPOL(1), .CPHA(1), .LSBFIRST(1))
      u_d2lsb (.rst_n(rst_n), .sclk(sclk_d2lsb), .cs_n(cs_n_d2lsb),
             .mosi(mosi_d2lsb), .miso(miso_d2lsb));

    string vcd_name;
    initial if ($value$plusargs("VCD=%s", vcd_name)) begin
        $dumpfile(vcd_name); $dumpvars(0, tb_top);
    end
endmodule
`default_nettype wire
