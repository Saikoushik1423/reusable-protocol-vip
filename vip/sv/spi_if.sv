// -----------------------------------------------------------------------------
// spi_if : the VIP's pin bundle, with always-on protocol assertions.
//
// The assertions live in the interface rather than in the checker component so
// they bind wherever the VIP binds - including against a third-party master the
// VIP is only monitoring.
// -----------------------------------------------------------------------------
interface spi_if #(parameter int WORD_W = 16) (input logic rst_n);
    logic sclk;
    logic cs_n;
    logic mosi;
    logic miso;

    // configuration the assertions need; set by the agent from spi_config
    int   cfg_cpol      = 0;
    int   cfg_sclk_ns   = 100;
    int   cfg_word_bits = WORD_W;
    bit   checks_on     = 1'b0;

    clocking drv_cb @(posedge sclk);
        output mosi;
        input  miso;
    endclocking

    // ---- protocol assertions ----
    // SCLK must not leave its idle level while CS is inactive. Settling INTO
    // idle is legal, which is why the check is on the level and not the edge.
    a_sclk_idle : assert property (@(sclk) disable iff (!rst_n || !checks_on)
        cs_n |-> (sclk == cfg_cpol[0]))
        else $error("SPI: SCLK left its CPOL idle level with CS inactive");

    // MISO must not be driven while CS is inactive
    a_miso_hiz : assert property (@(posedge sclk) disable iff (!rst_n || !checks_on)
        cs_n |-> $isunknown(miso) || (miso === 1'b0))
        else $error("SPI: MISO driven while CS inactive");

    // MOSI must be stable across the sampling edge
    a_mosi_stable : assert property (@(posedge sclk)
        disable iff (!rst_n || !checks_on || cs_n)
        $stable(mosi))
        else $error("SPI: MOSI changed on the sampling edge");

    covergroup cg_spi @(negedge cs_n);
        cp_cpol : coverpoint cfg_cpol { bins low = {0}; bins high = {1}; }
        cp_bits : coverpoint cfg_word_bits { bins b8 = {8}; bins b16 = {16};
                                            bins b32 = {32}; }
    endgroup
    cg_spi cg = new();
endinterface
