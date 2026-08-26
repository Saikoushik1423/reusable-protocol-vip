// -----------------------------------------------------------------------------
// spi_pkg : the UVM form of the same VIP.
//
// NOT EXECUTED in this repository - no open-source simulator elaborates uvm_pkg
// (see the README). It is the reviewable artifact and runs on VCS / Questa /
// Xcelium; the executed VIP is the Python one in ../ .
//
// The class structure deliberately mirrors the Python VIP one-for-one:
//   spi_config    <-> SpiConfig       spi_driver  <-> SpiDriver
//   spi_seq_item  <-> SpiTransfer     spi_monitor <-> SpiMonitor
//   spi_agent     <-> SpiAgent        spi_coverage<-> SpiCoverage
// -----------------------------------------------------------------------------
package spi_pkg;
    import uvm_pkg::*;
    `include "uvm_macros.svh"

    typedef enum { SPI_MASTER, SPI_PASSIVE } spi_role_e;

    // ---------------- configuration ----------------
    class spi_config extends uvm_object;
        `uvm_object_utils(spi_config)
        rand int unsigned mode;          // 0..3
        int unsigned word_bits   = 16;
        bit          msb_first   = 1'b1;
        bit          cs_active_low = 1'b1;
        int unsigned sclk_period_ns = 100;
        int unsigned cs_setup_ns  = 100;
        int unsigned cs_hold_ns   = 100;
        int unsigned cs_gap_ns    = 200;
        spi_role_e   role         = SPI_MASTER;

        constraint c_mode { mode inside {[0:3]}; }
        constraint c_bits { word_bits inside {[4:32]}; }

        function new(string name = "spi_config"); super.new(name); endfunction
        function bit cpol(); return (mode >> 1) & 1; endfunction
        function bit cpha(); return mode & 1; endfunction
        // SPI samples on the rising edge when CPOL == CPHA
        function bit sample_on_rising(); return cpol() == cpha(); endfunction
        function string describe();
            return $sformatf("mode %0d (CPOL=%0b CPHA=%0b), %0d-bit, %s-first, SCLK %0d ns",
                             mode, cpol(), cpha(), word_bits,
                             msb_first ? "MSB" : "LSB", sclk_period_ns);
        endfunction
    endclass

    // ---------------- transaction ----------------
    class spi_seq_item extends uvm_sequence_item;
        rand bit [31:0] mosi_words[];
        bit [31:0]      miso_words[];
        int unsigned    word_bits = 16;
        int unsigned    mode      = 0;

        `uvm_object_utils_begin(spi_seq_item)
            `uvm_field_array_int(mosi_words, UVM_ALL_ON | UVM_HEX)
            `uvm_field_array_int(miso_words, UVM_ALL_ON | UVM_HEX)
            `uvm_field_int(word_bits, UVM_ALL_ON | UVM_DEC)
            `uvm_field_int(mode, UVM_ALL_ON | UVM_DEC)
        `uvm_object_utils_end

        function new(string name = "spi_seq_item"); super.new(name); endfunction
        constraint c_len { mosi_words.size() inside {[1:8]}; }
    endclass

    typedef uvm_sequencer #(spi_seq_item) spi_sequencer;

    // ---------------- driver ----------------
    class spi_driver extends uvm_driver #(spi_seq_item);
        `uvm_component_utils(spi_driver)
        virtual spi_if vif;
        spi_config     cfg;

        function new(string n, uvm_component p); super.new(n, p); endfunction

        function void build_phase(uvm_phase phase);
            super.build_phase(phase);
            if (!uvm_config_db#(virtual spi_if)::get(this, "", "vif", vif))
                `uvm_fatal(get_type_name(), "vif not set")
            if (!uvm_config_db#(spi_config)::get(this, "", "cfg", cfg))
                `uvm_fatal(get_type_name(), "cfg not set")
        endfunction

        task run_phase(uvm_phase phase);
            spi_seq_item req;
            idle();
            forever begin
                seq_item_port.get_next_item(req);
                drive(req);
                seq_item_port.item_done(req);
            end
        endtask

        task idle();
            vif.sclk <= cfg.cpol();
            vif.cs_n <= cfg.cs_active_low;
            vif.mosi <= 1'b0;
        endtask

        function bit bit_of(bit [31:0] w, int i);
            return cfg.msb_first ? w[cfg.word_bits - 1 - i] : w[i];
        endfunction

        task drive(spi_seq_item req);
            int unsigned half = cfg.sclk_period_ns / 2;
            req.miso_words = new[req.mosi_words.size()];
            #(cfg.cs_gap_ns * 1ns);
            vif.sclk <= cfg.cpol();
            vif.cs_n <= ~cfg.cs_active_low;
            vif.mosi <= bit_of(req.mosi_words[0], 0);
            #(cfg.cs_setup_ns * 1ns);
            foreach (req.mosi_words[wi]) begin
                bit [31:0] got = '0;
                for (int i = 0; i < cfg.word_bits; i++) begin
                    if (cfg.cpha() == 0) begin
                        vif.mosi <= bit_of(req.mosi_words[wi], i);
                        #(half * 1ns);  vif.sclk <= ~cfg.cpol();
                        got = cfg.msb_first ? {got[30:0], vif.miso}
                                            : (got | (vif.miso << i));
                        #(half * 1ns);  vif.sclk <= cfg.cpol();
                    end else begin
                        #(half * 1ns);  vif.sclk <= ~cfg.cpol();
                        vif.mosi <= bit_of(req.mosi_words[wi], i);
                        #(half * 1ns);  vif.sclk <= cfg.cpol();
                        got = cfg.msb_first ? {got[30:0], vif.miso}
                                            : (got | (vif.miso << i));
                    end
                end
                req.miso_words[wi] = got;
            end
            #(cfg.cs_hold_ns * 1ns);
            vif.cs_n <= cfg.cs_active_low;
        endtask
    endclass

    // ---------------- monitor ----------------
    class spi_monitor extends uvm_monitor;
        `uvm_component_utils(spi_monitor)
        virtual spi_if vif;
        spi_config     cfg;
        uvm_analysis_port #(spi_seq_item) ap;

        function new(string n, uvm_component p);
            super.new(n, p); ap = new("ap", this);
        endfunction

        function void build_phase(uvm_phase phase);
            super.build_phase(phase);
            if (!uvm_config_db#(virtual spi_if)::get(this, "", "vif", vif))
                `uvm_fatal(get_type_name(), "vif not set")
            if (!uvm_config_db#(spi_config)::get(this, "", "cfg", cfg))
                `uvm_fatal(get_type_name(), "cfg not set")
        endfunction

        // Reconstructs from the WIRES only, never from the driver's intent, so
        // the same monitor works against a third-party master.
        task run_phase(uvm_phase phase);
            forever begin
                spi_seq_item t;
                bit [31:0] mo, mi;
                int nbits, nwords;
                bit [31:0] mos[$], mis[$];
                @(negedge vif.cs_n iff cfg.cs_active_low);
                t = spi_seq_item::type_id::create("t");
                t.word_bits = cfg.word_bits;
                t.mode      = cfg.mode;
                mo = 0; mi = 0; nbits = 0; mos.delete(); mis.delete();
                fork
                    begin : collect
                        forever begin
                            if (cfg.sample_on_rising()) @(posedge vif.sclk);
                            else                        @(negedge vif.sclk);
                            mo = cfg.msb_first ? {mo[30:0], vif.mosi} : (mo | (vif.mosi << nbits));
                            mi = cfg.msb_first ? {mi[30:0], vif.miso} : (mi | (vif.miso << nbits));
                            nbits++;
                            if (nbits == cfg.word_bits) begin
                                mos.push_back(mo); mis.push_back(mi);
                                mo = 0; mi = 0; nbits = 0;
                            end
                        end
                    end
                    begin : frame
                        @(posedge vif.cs_n iff cfg.cs_active_low);
                    end
                join_any
                disable fork;
                if (nbits != 0)
                    `uvm_error("SPI_PARTIAL",
                        $sformatf("CS went inactive with %0d bits of a %0d-bit word",
                                  nbits, cfg.word_bits))
                t.mosi_words = new[mos.size()];
                t.miso_words = new[mis.size()];
                foreach (mos[i]) t.mosi_words[i] = mos[i];
                foreach (mis[i]) t.miso_words[i] = mis[i];
                ap.write(t);
            end
        endtask
    endclass

    // ---------------- coverage ----------------
    class spi_coverage extends uvm_subscriber #(spi_seq_item);
        `uvm_component_utils(spi_coverage)
        int cv_mode, cv_bits, cv_len;

        covergroup cg;
            cp_mode : coverpoint cv_mode { bins m[] = {[0:3]}; }
            cp_bits : coverpoint cv_bits { bins b8={8}; bins b16={16}; bins b32={32}; }
            cp_len  : coverpoint cv_len  { bins single={1}; bins few={[2:4]};
                                           bins many={[5:$]}; }
            cx_mode_len : cross cp_mode, cp_len;
        endgroup

        function new(string n, uvm_component p); super.new(n, p); cg = new(); endfunction
        function void write(spi_seq_item t);
            cv_mode = t.mode; cv_bits = t.word_bits; cv_len = t.mosi_words.size();
            cg.sample();
        endfunction
    endclass

    // ---------------- agent ----------------
    class spi_agent extends uvm_agent;
        `uvm_component_utils(spi_agent)
        spi_config    cfg;
        spi_sequencer sqr;
        spi_driver    drv;
        spi_monitor   mon;
        spi_coverage  cov;
        uvm_analysis_port #(spi_seq_item) ap;

        function new(string n, uvm_component p);
            super.new(n, p); ap = new("ap", this);
        endfunction

        function void build_phase(uvm_phase phase);
            super.build_phase(phase);
            if (!uvm_config_db#(spi_config)::get(this, "", "cfg", cfg))
                `uvm_fatal(get_type_name(), "cfg not set")
            uvm_config_db#(spi_config)::set(this, "*", "cfg", cfg);
            mon = spi_monitor::type_id::create("mon", this);
            cov = spi_coverage::type_id::create("cov", this);
            if (cfg.role == SPI_MASTER) begin
                sqr = spi_sequencer::type_id::create("sqr", this);
                drv = spi_driver::type_id::create("drv", this);
            end
        endfunction

        function void connect_phase(uvm_phase phase);
            super.connect_phase(phase);
            mon.ap.connect(ap);
            mon.ap.connect(cov.analysis_export);
            if (cfg.role == SPI_MASTER)
                drv.seq_item_port.connect(sqr.seq_item_export);
        endfunction
    endclass

    // ---------------- sequences ----------------
    class spi_base_seq extends uvm_sequence #(spi_seq_item);
        `uvm_object_utils(spi_base_seq)
        function new(string name = "spi_base_seq"); super.new(name); endfunction
    endclass

    class spi_burst_seq extends spi_base_seq;
        `uvm_object_utils(spi_burst_seq)
        bit [31:0] words[];
        function new(string name = "spi_burst_seq"); super.new(name); endfunction
        task body();
            spi_seq_item req = spi_seq_item::type_id::create("req");
            start_item(req);
            req.mosi_words = new[words.size()];
            foreach (words[i]) req.mosi_words[i] = words[i];
            finish_item(req);
        endtask
    endclass

    class spi_random_seq extends spi_base_seq;
        `uvm_object_utils(spi_random_seq)
        rand int unsigned n_transfers = 8;
        function new(string name = "spi_random_seq"); super.new(name); endfunction
        task body();
            repeat (n_transfers) begin
                spi_seq_item req = spi_seq_item::type_id::create("req");
                start_item(req);
                if (!req.randomize())
                    `uvm_fatal(get_type_name(), "randomize failed")
                finish_item(req);
            end
        endtask
    endclass
endpackage
