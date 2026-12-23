// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// Pure-Verilog self-checking testbench for the protoemu cluster RTL.
// Three engines on one wired bus with pull-ups; the testbench can also pull
// lanes low itself (ext_pull) to act as an independent reference device.
// Programs come from the assembler as programs/*.mem (asm/gen_mem.py).
// Any failed check prints FAIL and stops with $fatal (non-zero exit); a clean
// run ends with "SELFCHECK PASS".   Run: cd test && make selfcheck
//
// Checks (plan.mmd step B7 "round-trip tests", B8 groundwork, checklist 1, 5, 8):
//   round trips   UART / SPI full duplex / I2C with A, B and MON, fixed and random data and periods
//   reference     an independent UART talker in this file, with +-2.5% bit-length error
//   broken waves  bad stop bit (flagged at the stop row, then recovers), start glitch,
//                 SPI clock stopped (watchdog), SPI CS released mid-byte, I2C with no target
//   roles         a MON engine never drives a pin; no push-pull contention ever
//   detector      one shared image, three MON engines at three baud guesses: only the right one scores
//   lemma         every single-row lane-op/owner combination: owner drives, others check, no errors
//                 at P >= 4; fails at P = 3 (the documented minimum)
//   lab-b         N14: obs=track keeps a listener locked on a long stream at +-4% clock mismatch,
//                 fixed timing does not
//   readback      readback (row bit 40): arbitration, clock stretching, engine target stretch, readback lemma
//   N16 (lab-b)   NRZI data lanes: USB-shaped packets on a differential pair (NRZI + N15 polarity),
//                 A->B round trip with clock mismatch, an independent reference NRZI talker,
//                 an NRZ control that must fail, a broken end of packet (plan C3; checklist 3, 8)
//   USB LS (lab-b) engine bit stuffing + CRC16 (usb_ls.pasm): engine-made packets checked by an
//                 independent Verilog decoder; a reference talker at +-3% with good / bad-CRC /
//                 unstuffed packets
//   SRAM (lab-b)  the three engines share one IHP RM_IHPSG13_1P_256x48 behavioural model with fixed
//                 turns; a twin cluster with the old flip-flop image runs in lockstep and every output is
//                 compared on every clock edge of every test (plan B5/D1: same rows, same cycles, FL = NENG + 1)
//   idea 2        several listeners: an unknown UART baud found by 3 listeners at 3 guesses plus the
//                 edge probe; UART vs SPI vs I2C told apart by 3 listeners running different protocols
//   idea 3        interposer: engine 0 listens, the bridge edits matching bytes, engine 1 re-sends
//   N15           lane polarity: SPI modes 0-3 from two programs (CPOL = SCK polarity bit), checked
//                 by an independent sniffer that decodes the pins per the SPI mode definition and by
//                 an independent reference SPI controller in every mode (plan B6, B7; checklist 1, 5)
`default_nettype none
`timescale 1ns / 1ps

module tb_selfcheck;
`include "programs/programs.vh"
    localparam NL   = NLANES;
    localparam NENG = 4;               // engine 3 is parked (run_mask) in the older tests
`ifdef LAB_C
    localparam FL = 2;               // private memory per engine
`else
`ifdef ONE_MEMORY
    localparam FL = NENG + 1;        // earlier build: one shared memory, no prefetch, a row lasts P + 5
`else
    localparam FL = 1;               // the chip's core: two memories and prefetch, a row lasts P + 1 (from P = 5)
`endif
`endif

    reg clk = 0, rst_n = 0, run = 0;
    reg [NENG-1:0] run_mask = 4'b0111;  // engines that start when run goes high
    always #5 clk = ~clk;

    reg [1:0]  role [0:NENG-1];
    reg [7:0]  ev   [0:NENG-1];
    reg [15:0] p0e  [0:NENG-1];
    reg [15:0] p1e  [0:NENG-1];     // P1 per engine (I2C high phase); load() sets it to P0
    reg [15:0] wdt;
    reg [NL-1:0] od;
    reg [NL-1:0] inv = 0;            // N15 lane polarity, all engines
    reg [NL-1:0] nrzi = 0;           // N16 NRZI data lanes, engines 0 and 1
    reg          nrzi_mon = 1;       // engine 2 uses nrzi too unless cleared (control runs)
    // bridge (N17, ported from lab-c) and the idea 3 edit rule
    reg [NENG-1:0]   bridge = 0;
    reg              edit_en = 0;
    reg [7:0]        edit_m = 0, edit_k = 0, edit_r = 0;
    wire [7:0]       edit_cnt, r_edit_cnt;
    // per-engine bit order, entry row and lane shift (engine lane i sits on bus lane
    // (i + shift) mod NL, standing in for the top's pin modes)
    reg [1:0]        usbc = 0;       // USB helpers for every engine: {CRC16, bit stuffing}
    reg              per_eng = 0;    // 1 = use lse/ent below instead of lsb / entry 0
    reg [NENG-1:0]   lse = 0;
    reg [8*NENG-1:0] ent = 0;
    reg [3*NENG-1:0] lshp = 0;
    function [NL-1:0] rotl(input [NL-1:0] v, input [2:0] sh);
        rotl = (sh == 0) ? v : ((v << sh) | (v >> (NL - sh)));
    endfunction
    function [NL-1:0] rotr(input [NL-1:0] v, input [2:0] sh);
        rotr = (sh == 0) ? v : ((v >> sh) | (v << (NL - sh)));
    endfunction
    reg        lsb;
    reg        mem_we;
    reg [7:0]  mem_waddr;
    reg [ROW_BITS-1:0] mem_wdata;
    reg [NENG-1:0] tx_wr, rx_rd;
    reg [7:0]  tx_data;

    wire [NENG*NL-1:0] lane_val, lane_oe;
    wire [NENG*8-1:0]  rx_data, pc, err_count, valid_count, err_pc;
    wire [NENG-1:0]    rx_empty, tx_full, err_latched, halted;
    wire [NENG*2-1:0]  err_code;
    wire [NENG*16-1:0] err_tick;
    wire [NENG*3-1:0]  err_lane;

    // ---------------- wired bus ----------------
    reg [NL-1:0] ext_pull = 0;       // the testbench as an outside device (open drain)
    reg [NL-1:0] pull, hi_drv;
    integer k;
    always @* begin
        pull = ext_pull; hi_drv = 0;
        for (k = 0; k < NENG; k = k + 1) begin
            pull   = pull   | rotl(lane_oe[k*NL +: NL] & ~lane_val[k*NL +: NL], lshp[k*3 +: 3]);
            hi_drv = hi_drv | rotl(lane_oe[k*NL +: NL] &  lane_val[k*NL +: NL], lshp[k*3 +: 3]);
        end
    end
    wire [NL-1:0] bus = ~pull;
    wire [NENG*NL-1:0] lin;
    genvar gl;
    generate for (gl = 0; gl < NENG; gl = gl + 1) begin : lsh_in
        assign lin[gl*NL +: NL] = rotr(bus, lshp[gl*3 +: 3]);
    end endgenerate

    // ---------------- always-on checks ----------------
    integer contention = 0;
    always @(posedge clk) if (run && |(hi_drv & pull)) contention = contention + 1;
    integer kk;
    always @(posedge clk)
        for (kk = 0; kk < NENG; kk = kk + 1)
            if (run && role[kk] == 2'd2 && lane_oe[kk*NL +: NL] != 0) begin
                $display("FAIL: MON engine %0d drove lanes %b at %0t", kk, lane_oe[kk*NL +: NL], $time);
                $fatal(1);
            end

    // ---------------- N15: independent SPI sniffer ----------------
    // Decodes lanes cs=0 sck=1 mosi=2 miso=3 straight from the bus, by the SPI
    // mode definition only: CPOL = idle SCK level, CPHA = 0 samples on the
    // leading edge, 1 on the trailing edge. Knows nothing about the engine.
    reg [1:0] sn_mode = 0;
    reg       sn_on = 0, sn_sck_q = 0;
    reg [7:0] sn_mosi, sn_miso;
    integer   sn_bits = 0, sn_n = 0, sn_bad = 0;
    reg [7:0] sn_q [0:63];           // mosi, miso, mosi, miso, ...
    reg       sn_cs_q = 1;
    always @(posedge clk) begin
        if (sn_on) begin
            if (sn_cs_q && !bus[0] && bus[1] != sn_mode[1]) sn_bad = sn_bad + 1;   // CS fell, SCK not at CPOL
            if (!sn_cs_q && bus[0] && sn_bits != 0) sn_bad = sn_bad + 1;           // CS rose mid-byte
            if (bus[0]) sn_bits = 0;
            else if (bus[1] != sn_sck_q && ((sn_sck_q == sn_mode[1]) ^ sn_mode[0])) begin
                sn_mosi = {sn_mosi[6:0], bus[2]}; sn_miso = {sn_miso[6:0], bus[3]};
                sn_bits = sn_bits + 1;
                if (sn_bits == 8) begin
                    sn_q[sn_n] = sn_mosi; sn_q[sn_n + 1] = sn_miso; sn_n = sn_n + 2; sn_bits = 0;
                end
            end
        end
        sn_sck_q <= bus[1]; sn_cs_q <= bus[0];
    end

`ifdef ONE_MEMORY
    // ---------------- shared program memory: one IHP 256x48 SRAM ----------------
    // The cluster under test fetches from the IHP behavioural model of the
    // RM_IHPSG13_1P_256x48 macro, wired as in src/project.v (one port: a row write
    // or the fetch read of the engine whose turn it is, each edge).
    wire [7:0]  prog_addr;
    wire [47:0] sram_dout;
    RM_IHPSG13_1P_256x48_c2_bm_bist sram (
        .A_CLK(clk), .A_MEN(1'b1), .A_WEN(mem_we), .A_REN(~mem_we),
        .A_ADDR(mem_we ? mem_waddr : prog_addr), .A_DIN(mem_wdata), .A_DLY(1'b1),
        .A_DOUT(sram_dout), .A_BM({48{1'b1}}),
        .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0),
        .A_BIST_REN(1'b0), .A_BIST_ADDR(8'd0), .A_BIST_DIN(48'd0), .A_BIST_BM(48'd0));
    `define DUT_CORE  protoemu_cluster #(.NENG(NENG), .DEPTH(256), .AW(8), .FIFO_AW(4), .EXT_MEM(1))
    `define TWIN_CORE protoemu_cluster #(.NENG(NENG), .DEPTH(256), .AW(8), .FIFO_AW(4), .EXT_MEM(0))
    `define WE        {`MEMWE_W{mem_we}}
    `define NO_IMAGE  48'd0
`else
    // ---------------- program memories: two IHP 256x48 SRAMs, as in src/project.v ----------------
    // The core under test is the chip's own (src/protoemu_hcore.v: two blocks of 2 engines,
    // prefetch, loop buffer). Both memories hold the same image, the host's default.
    wire [15:0] prog_addr;
    wire [95:0] sram_dout;
    genvar gm;
    generate for (gm = 0; gm < 2; gm = gm + 1) begin : mems
        RM_IHPSG13_1P_256x48_c2_bm_bist sram (
            .A_CLK(clk), .A_MEN(1'b1), .A_WEN(mem_we), .A_REN(~mem_we),
            .A_ADDR(mem_we ? mem_waddr : prog_addr[gm*8 +: 8]), .A_DIN(mem_wdata), .A_DLY(1'b1),
            .A_DOUT(sram_dout[gm*48 +: 48]), .A_BM({48{1'b1}}),
            .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0),
            .A_BIST_REN(1'b0), .A_BIST_ADDR(8'd0), .A_BIST_DIN(48'd0), .A_BIST_BM(48'd0));
    end endgenerate
    `define DUT_CORE  protoemu_hcore #(.DEPTH(256), .AW(8), .FIFO_AW(4), .EXT_MEM(1))
    `define TWIN_CORE protoemu_hcore #(.DEPTH(256), .AW(8), .FIFO_AW(4), .EXT_MEM(0))
    `define WE        {2{mem_we}}
    `define NO_IMAGE  96'd0
`endif

    `DUT_CORE cl (
        .clk(clk), .rst_n(rst_n), .mem_we(`WE), .mem_waddr(mem_waddr), .mem_wdata(mem_wdata),
        .prog_addr(prog_addr), .prog_data(sram_dout),
        .run(run ? run_mask : {NENG{1'b0}}), .role({role[3], role[2], role[1], role[0]}), .p0({p0e[3], p0e[2], p0e[1], p0e[0]}),
        .p1({p1e[3], p1e[2], p1e[1], p1e[0]}), .p2({NENG{16'd1}}), .wdt({NENG{wdt}}), .od({NENG{od}}), .inv({NENG{inv}}), .nrzi({{NL{1'b0}}, nrzi & {NL{nrzi_mon}}, nrzi, nrzi}), .usbcfg({NENG{usbc}}),
        .lsb_first(per_eng ? lse : {NENG{lsb}}), .errvec({ev[3], ev[2], ev[1], ev[0]}),
        .entry(per_eng ? ent : {NENG{8'd0}}),
        .bridge(bridge), .edit_en(edit_en), .edit_m(edit_m), .edit_k(edit_k), .edit_r(edit_r), .edit_clr(1'b0),
        .lane_in(lin), .lane_val(lane_val), .lane_oe(lane_oe),
        .tx_wr(tx_wr), .tx_data(tx_data), .tx_full(tx_full), .rx_rd(rx_rd), .rx_data(rx_data),
        .rx_empty(rx_empty), .pc(pc), .err_count(err_count), .valid_count(valid_count),
        .err_pc(err_pc), .err_latched(err_latched), .halted(halted), .err_code(err_code),
        .err_tick(err_tick), .err_lane(err_lane), .edit_count(edit_cnt));

    // ---------------- SRAM vs flop lockstep (plan B5/D1) ----------------
    // A twin cluster with the old flip-flop image (EXT_MEM = 0) gets the same
    // inputs every cycle. Every output is compared on every clock edge for the
    // whole run (all tests below): any extra wait state, wrong turn or wrong row
    // from the shared SRAM shows up as a mismatch on the first cycle it matters.
    // Equal outputs every cycle = same per-cycle behaviour and cycle counts.
    wire [NENG*NL-1:0] r_lane_val, r_lane_oe;
    wire [NENG*8-1:0]  r_rx_data, r_pc, r_err_count, r_valid_count, r_err_pc;
    wire [NENG-1:0]    r_rx_empty, r_tx_full, r_err_latched, r_halted;
    wire [NENG*2-1:0]  r_err_code;
    wire [NENG*16-1:0] r_err_tick;
    wire [NENG*3-1:0]  r_err_lane;
    `TWIN_CORE twin (
        .clk(clk), .rst_n(rst_n), .mem_we(`WE), .mem_waddr(mem_waddr), .mem_wdata(mem_wdata),
        .prog_addr(), .prog_data(`NO_IMAGE),
        .run(run ? run_mask : {NENG{1'b0}}), .role({role[3], role[2], role[1], role[0]}), .p0({p0e[3], p0e[2], p0e[1], p0e[0]}),
        .p1({p1e[3], p1e[2], p1e[1], p1e[0]}), .p2({NENG{16'd1}}), .wdt({NENG{wdt}}), .od({NENG{od}}), .inv({NENG{inv}}), .nrzi({{NL{1'b0}}, nrzi & {NL{nrzi_mon}}, nrzi, nrzi}), .usbcfg({NENG{usbc}}),
        .lsb_first(per_eng ? lse : {NENG{lsb}}), .errvec({ev[3], ev[2], ev[1], ev[0]}),
        .entry(per_eng ? ent : {NENG{8'd0}}),
        .bridge(bridge), .edit_en(edit_en), .edit_m(edit_m), .edit_k(edit_k), .edit_r(edit_r), .edit_clr(1'b0),
        .lane_in(lin), .lane_val(r_lane_val), .lane_oe(r_lane_oe),
        .tx_wr(tx_wr), .tx_data(tx_data), .tx_full(r_tx_full), .rx_rd(rx_rd), .rx_data(r_rx_data),
        .rx_empty(r_rx_empty), .pc(r_pc), .err_count(r_err_count), .valid_count(r_valid_count),
        .err_pc(r_err_pc), .err_latched(r_err_latched), .halted(r_halted), .err_code(r_err_code),
        .err_tick(r_err_tick), .err_lane(r_err_lane), .edit_count(r_edit_cnt));
    localparam SIGW = NENG*(2*NL + 5*8 + 4 + 2 + 16 + 3) + 8;
    wire [SIGW-1:0] sig_dut = {lane_val, lane_oe, rx_data, pc, err_count, valid_count, err_pc,
        rx_empty, tx_full, err_latched, halted, err_code, err_tick, err_lane, edit_cnt};
    wire [SIGW-1:0] sig_ref = {r_lane_val, r_lane_oe, r_rx_data, r_pc, r_err_count, r_valid_count, r_err_pc,
        r_rx_empty, r_tx_full, r_err_latched, r_halted, r_err_code, r_err_tick, r_err_lane, r_edit_cnt};
    integer lock_cycles = 0, run_cycles = 0;
    always @(posedge clk) begin
        if (rst_n && !mem_we) begin
            if (sig_dut !== sig_ref) begin
                $display("FAIL: SRAM build differs from the flop build at %0t: pc %h vs %h, lanes %b vs %b",
                         $time, pc, r_pc, lane_val, r_lane_val);
                $fatal(1);
            end
            lock_cycles = lock_cycles + 1;
            if (run) run_cycles = run_cycles + 1;
        end
    end

    // ---------------- helpers ----------------
    reg [ROW_BITS-1:0] img [0:255];
    integer i, j, n, seed = 20261213;

    function [7:0] errc(input integer e); errc = err_count[e*8 +: 8]; endfunction
    function [7:0] frames(input integer e); frames = valid_count[e*8 +: 8]; endfunction

    task fail(input [8*80-1:0] msg);
        begin $display("FAIL: %0s", msg); $fatal(1); end
    endtask

    task write_image(input integer rows);
        begin
            run = 0; rst_n = 0; tx_wr = 0; rx_rd = 0; tx_data = 0; ext_pull = 0; contention = 0;
            @(negedge clk);
            mem_we = 1;
            for (i = 0; i < rows; i = i + 1) begin
                mem_waddr = i; mem_wdata = img[i];
                @(negedge clk);
            end
            mem_we = 0;
            rst_n = 1;
            @(negedge clk);          // one cycle with run=0 loads entry
        end
    endtask

    task load(input [8*32-1:0] file, input integer rows, input [NL-1:0] od_i, input lsb_i,
              input [7:0] ea, input [7:0] eb, input [7:0] em, input [15:0] p);
        begin
            for (i = 0; i < 256; i = i + 1) img[i] = 0;
            $readmemh(file, img, 0, rows - 1);
            role[0] = 2'd0; role[1] = 2'd1; role[2] = 2'd2; role[3] = 2'd2;
            ev[0] = ea; ev[1] = eb; ev[2] = em; ev[3] = em;
            run_mask = 4'b0111; bridge = 0; edit_en = 0; per_eng = 0; lshp = 0;
            p0e[0] = p; p0e[1] = p; p0e[2] = p; p0e[3] = p; wdt = 16'd4000;
            p1e[0] = p; p1e[1] = p; p1e[2] = p; p1e[3] = p; od = od_i; lsb = lsb_i; inv = 0; nrzi = 0; nrzi_mon = 1;
            write_image(256);
        end
    endtask

    task push(input integer e, input [7:0] b);
        begin tx_wr = 0; tx_wr[e] = 1; tx_data = b; @(negedge clk); tx_wr = 0; end
    endtask

    reg [7:0] exp_q [0:63];          // expected bytes for expect_rx
    task expect_rx(input integer e, input [8*24-1:0] what, input integer cnt);
        reg [7:0] got;
        begin
            for (j = 0; j < cnt; j = j + 1) begin
                if (rx_empty[e]) begin
                    $display("FAIL %0s: engine %0d RX empty after %0d of %0d bytes", what, e, j, cnt); $fatal(1);
                end
                got = rx_data[e*8 +: 8];
                if (got !== exp_q[j]) begin
                    $display("FAIL %0s: engine %0d byte %0d = %02h, expected %02h", what, e, j, got, exp_q[j]);
                    $fatal(1);
                end
                rx_rd = 0; rx_rd[e] = 1; @(negedge clk); rx_rd = 0;
            end
            if (!rx_empty[e]) begin $display("FAIL %0s: engine %0d has extra RX bytes", what, e); $fatal(1); end
        end
    endtask

    task drain(input integer e);
        begin
            while (!rx_empty[e]) begin rx_rd = 0; rx_rd[e] = 1; @(negedge clk); rx_rd = 0; end
        end
    endtask

    task expect_clean(input [8*24-1:0] what, input [7:0] frames_b);
        integer e;
        begin
            for (e = 0; e < NENG; e = e + 1)
                if (errc(e) != 0) begin
                    $display("FAIL %0s: engine %0d err_count %0d (code %0d pc %0d lane %0d)", what, e,
                             errc(e), err_code[e*2 +: 2], err_pc[e*8 +: 8], err_lane[e*3 +: 3]);
                    $fatal(1);
                end
            if (frames(1) != frames_b) begin
                $display("FAIL %0s: listener counted %0d frames, expected %0d", what, frames(1), frames_b);
                $fatal(1);
            end
            if (contention != 0) begin $display("FAIL %0s: bus contention", what); $fatal(1); end
        end
    endtask

    task expect_err(input integer e, input [8*24-1:0] what, input [1:0] code, input [7:0] epc, input [2:0] lane);
        begin
            if (!err_latched[e] || err_code[e*2 +: 2] != code || err_pc[e*8 +: 8] != epc ||
                err_lane[e*3 +: 3] != lane) begin
                $display("FAIL %0s: engine %0d latched=%0d code %0d pc %0d lane %0d, expected code %0d pc %0d lane %0d",
                         what, e, err_latched[e], err_code[e*2 +: 2], err_pc[e*8 +: 8], err_lane[e*3 +: 3],
                         code, epc, lane);
                $fatal(1);
            end
        end
    endtask

    // independent reference UART talker on lane 0 (8N1, LSB first); bitlen in cycles
    task ref_uart(input [7:0] b, input integer bitlen, input stop_bit);
        integer t;
        begin
            ext_pull[0] = 1; repeat (bitlen) @(negedge clk);                  // start
            for (t = 0; t < 8; t = t + 1) begin
                ext_pull[0] = ~b[t]; repeat (bitlen) @(negedge clk);
            end
            ext_pull[0] = ~stop_bit; repeat (bitlen) @(negedge clk);          // stop
            ext_pull[0] = 0; repeat (bitlen) @(negedge clk);                   // idle gap
        end
    endtask

    // ---------------- lemma: every single-row combination ----------------
    function [ROW_BITS-1:0] lane_field(input [7:0] ops, input [3:0] own);
        integer q;
        begin
            lane_field = 0;
            for (q = 0; q < 4; q = q + 1)
                lane_field[3*q +: 3] = {own[q], ops[2*q +: 2]};
        end
    endfunction

    // ---------------- PS/2 reference device (the testbench, through ext_pull) ----------------
    // clk = lane 0, dat = lane 1, both open drain. H = half a CLK period in cycles.
    function oddpar(input [7:0] b); oddpar = ~^b; endfunction      // bit that makes the 1s odd
    // Device -> host: start, 8 bits LSB first, parity, stop. Data changes while CLK is high.
    task ref_ps2_send(input [7:0] b, input pbit, input stopb, input integer H);
        reg [10:0] fr; integer t;
        begin
            fr = {stopb, pbit, b, 1'b0};
            for (t = 0; t < 11; t = t + 1) begin
                repeat (H / 2) @(negedge clk);
                ext_pull[1] = ~fr[t];                          // set data while CLK is high
                repeat (H - H / 2) @(negedge clk);
                ext_pull[0] = 1; repeat (H) @(negedge clk);    // CLK low: host reads
                ext_pull[0] = 0;
            end
            ext_pull[1] = 0; repeat (4 * H) @(negedge clk);
        end
    endtask
    // Host -> device: wait for the request (CLK low, then CLK released with DATA low), make
    // 11 clocks reading DATA while CLK is high, then the ACK clock with DATA pulled low.
    task ref_ps2_recv(input integer H, output [7:0] b, output pbit, output ok);
        reg [10:0] fr; integer t;
        begin
            ok = 1;
            while (bus[0] !== 1'b0) @(negedge clk);
            while (bus[0] !== 1'b1) @(negedge clk);
            if (bus[1] !== 1'b0) ok = 0;                       // request to send = DATA low
            repeat (H) @(negedge clk);
            for (t = 0; t < 11; t = t + 1) begin
                ext_pull[0] = 1; repeat (H) @(negedge clk);    // CLK low: host changes DATA
                ext_pull[0] = 0; repeat (H / 2) @(negedge clk);
                fr[t] = bus[1];                                // read while CLK is high
                repeat (H - H / 2) @(negedge clk);
            end
            ext_pull[1] = 1;                                   // ACK
            ext_pull[0] = 1; repeat (H) @(negedge clk);
            ext_pull[0] = 0; repeat (H) @(negedge clk);
            ext_pull[1] = 0; repeat (2 * H) @(negedge clk);
            b = fr[8:1]; pbit = fr[9];
            if (fr[0] !== 1'b0 || fr[10] !== 1'b1) ok = 0;
        end
    endtask
    // UART 8E1 reference transmitter: start, 8 bits LSB first, parity bit, stop.
    task ref_uart_p(input [7:0] b, input integer bitlen, input pbit);
        integer t;
        begin
            ext_pull[0] = 1; repeat (bitlen) @(negedge clk);
            for (t = 0; t < 8; t = t + 1) begin ext_pull[0] = ~b[t]; repeat (bitlen) @(negedge clk); end
            ext_pull[0] = ~pbit; repeat (bitlen) @(negedge clk);
            ext_pull[0] = 0; repeat (2 * bitlen) @(negedge clk);
        end
    endtask

    // SCL timing monitor: shortest period, low and high time seen since scl_reset()
    integer scl_per = 0, scl_lo = 0, scl_hi = 0, scl_tr = 0, scl_tf = 0, scl_n = 0;
    reg scl_q = 1;
    task scl_reset; begin scl_per = 1 << 30; scl_lo = 1 << 30; scl_hi = 1 << 30; scl_n = 0; scl_tr = 0; scl_tf = 0; end endtask
    always @(posedge clk) begin
        if (run && !scl_q && bus[0]) begin                         // rise
            if (scl_n > 0 && run_cycles - scl_tr < scl_per) scl_per = run_cycles - scl_tr;
            if (scl_n > 0 && run_cycles - scl_tf < scl_lo) scl_lo = run_cycles - scl_tf;
            scl_tr = run_cycles; scl_n = scl_n + 1;
        end
        if (run && scl_q && !bus[0]) begin                         // fall
            if (scl_n > 0 && run_cycles - scl_tr < scl_hi) scl_hi = run_cycles - scl_tr;
            scl_tf = run_cycles;
        end
        scl_q = bus[0];
    end

    // ---------------- I2C reference target: a register device (the testbench, via ext_pull) ----------------
    // Address rt_addr. Write phase: first byte sets the register pointer, later bytes are
    // stored. Read phase: sends rt_mem[ptr++], continues while the controller ACKs.
    // rt_stretch > 0: holds SCL low that many cycles after every controller SCL fall.
    reg rt_en = 0, rt_scl_q = 1, rt_sda_q = 1, rt_rd = 0;
    reg [6:0] rt_addr = 7'h50;
    reg [7:0] rt_mem [0:255];
    reg [7:0] rt_ptr = 0, rt_sh = 0;
    integer rt_st = 0, rt_bit = 0, rt_nb = 0, rt_hold = 0, rt_stretch = 0;
    integer rt_acks = 0, rt_nacks = 0, rt_starts = 0, rt_stops = 0, rt_stretched = 0;
    always @(posedge clk) begin : rt_dev
        reg scl, sda;
        scl = bus[0]; sda = bus[1];
        if (!rt_en) begin rt_st = 0; rt_hold = 0; end
        else begin
            if (rt_hold > 0) begin rt_hold = rt_hold - 1; if (rt_hold == 0) ext_pull[0] = 0; end
            if (rt_scl_q && scl && rt_sda_q && !sda) begin             // START or repeated START
                rt_st = 1; rt_bit = 0; rt_nb = 0; rt_starts = rt_starts + 1;
            end else if (rt_scl_q && scl && !rt_sda_q && sda) begin    // STOP
                rt_st = 0; ext_pull[1] = 0; rt_stops = rt_stops + 1;
            end else if (!rt_scl_q && scl) begin                       // SCL rise
                if (rt_st == 1 && rt_bit < 8) begin rt_sh = {rt_sh[6:0], sda}; rt_bit = rt_bit + 1; end
                else if (rt_st == 2 && rt_bit == 9) begin
                    if (!sda) rt_acks = rt_acks + 1; else begin rt_nacks = rt_nacks + 1; rt_st = 3; end
                end
            end else if (rt_scl_q && !scl) begin                       // SCL fall
                if (rt_stretch > 0 && rt_st != 0) begin ext_pull[0] = 1; rt_hold = rt_stretch; rt_stretched = rt_stretched + 1; end
                if (rt_st == 1) begin
                    if (rt_bit == 8) begin                             // byte in: ACK it?
                        if (rt_nb == 0) begin
                            if (rt_sh[7:1] == rt_addr) begin ext_pull[1] = 1; rt_rd = rt_sh[0]; end
                            else rt_st = 0;                            // not us: no ACK
                        end else begin
                            if (rt_nb == 1) rt_ptr = rt_sh; else begin rt_mem[rt_ptr] = rt_sh; rt_ptr = rt_ptr + 1; end
                            ext_pull[1] = 1;
                        end
                        rt_bit = 9;
                    end else if (rt_bit == 9) begin                    // end of our ACK
                        ext_pull[1] = 0; rt_bit = 0;
                        if (rt_nb == 0 && rt_rd) begin                 // read: first data bit now
                            rt_st = 2; rt_sh = rt_mem[rt_ptr]; rt_ptr = rt_ptr + 1;
                            ext_pull[1] = ~rt_sh[7]; rt_bit = 1;
                        end
                        rt_nb = rt_nb + 1;
                    end
                end else if (rt_st == 2) begin
                    if (rt_bit < 8) begin ext_pull[1] = ~rt_sh[7 - rt_bit]; rt_bit = rt_bit + 1; end
                    else if (rt_bit == 8) begin ext_pull[1] = 0; rt_bit = 9; end       // controller's ACK slot
                    else begin                                                      // ACKed: next byte
                        rt_sh = rt_mem[rt_ptr]; rt_ptr = rt_ptr + 1;
                        ext_pull[1] = ~rt_sh[7]; rt_bit = 1;
                    end
                end
            end
        end
        rt_scl_q = scl; rt_sda_q = sda;
    end
    task rt_reset(input integer stretch);
        begin
            rt_en = 1; rt_stretch = stretch; rt_acks = 0; rt_nacks = 0; rt_starts = 0; rt_stops = 0; rt_stretched = 0;
            rt_st = 0; rt_ptr = 0;
        end
    endtask

    // I2C reference controller (the testbench): register read from a target engine.
    // H = half an SCL period in cycles. Returns the bytes read and the target's ACKs.
    task rc_half(input integer H); begin repeat (H) @(negedge clk); end endtask
    task rc_byte(input [7:0] b, input integer H, output ack);
        integer t;
        begin
            for (t = 7; t >= 0; t = t - 1) begin
                ext_pull[1] = ~b[t]; rc_half(H);                   // data while SCL low
                ext_pull[0] = 0; rc_half(H);                       // SCL high
                ext_pull[0] = 1;
            end
            ext_pull[1] = 0; rc_half(H);                           // let SDA go for the ACK
            ext_pull[0] = 0; rc_half(H / 2); ack = ~bus[1]; rc_half(H - H / 2);
            ext_pull[0] = 1;
        end
    endtask
    task rc_read_byte(input give_ack, input integer H, output [7:0] b);
        integer t;
        begin
            ext_pull[1] = 0;
            for (t = 7; t >= 0; t = t - 1) begin
                rc_half(H);
                ext_pull[0] = 0; rc_half(H / 2); b[t] = bus[1]; rc_half(H - H / 2);
                ext_pull[0] = 1;
            end
            ext_pull[1] = give_ack; rc_half(H);                    // ACK = pull SDA low
            ext_pull[0] = 0; rc_half(H);
            ext_pull[0] = 1;
        end
    endtask
    task rc_reg_read(input [6:0] a, input [7:0] rg, input integer H, output [7:0] d0, output [7:0] d1, output [2:0] acks);
        reg k0, k1, k2;
        begin
            ext_pull = 0; rc_half(H);
            ext_pull[1] = 1; rc_half(H); ext_pull[0] = 1;                       // START
            rc_byte({a, 1'b0}, H, k0); rc_byte(rg, H, k1);
            ext_pull[1] = 0; rc_half(H); ext_pull[0] = 0; rc_half(H);           // repeated START
            ext_pull[1] = 1; rc_half(H); ext_pull[0] = 1;
            rc_byte({a, 1'b1}, H, k2);
            rc_read_byte(1'b1, H, d0); rc_read_byte(1'b0, H, d1);              // ACK, then NACK
            ext_pull[1] = 1; rc_half(H); ext_pull[0] = 0; rc_half(H);           // STOP
            ext_pull[1] = 0; rc_half(2 * H);
            acks = {k2, k1, k0};
        end
    endtask

    // UART on any bus lane, reentrant (automatic) so several lines run at once with fork/join
    task automatic uart_tx_l(input integer ln, input [7:0] bv, input integer bitlen);
        integer t;
        begin
            ext_pull[ln] = 1; repeat (bitlen) @(negedge clk);
            for (t = 0; t < 8; t = t + 1) begin ext_pull[ln] = ~bv[t]; repeat (bitlen) @(negedge clk); end
            ext_pull[ln] = 0; repeat (2 * bitlen) @(negedge clk);                   // stop + idle
        end
    endtask
    task automatic uart_rx_l(input integer ln, input integer bitlen, output [7:0] bv, output ok);
        integer t;
        begin
            ok = 1;
            while (bus[ln] !== 1'b0) @(negedge clk);
            repeat (bitlen / 2) @(negedge clk);
            if (bus[ln] !== 1'b0) ok = 0;
            for (t = 0; t < 8; t = t + 1) begin repeat (bitlen) @(negedge clk); bv[t] = bus[ln]; end
            repeat (bitlen) @(negedge clk);
            if (bus[ln] !== 1'b1) ok = 0;
        end
    endtask
    reg [7:0] dx_q [0:15], dy_q [0:15];

    task lemma(input [15:0] P, input rb, output integer fails);
        integer c, o, q;
        reg [7:0] ops, pre_ops;
        reg has_dat;
        begin
            fails = 0;
            role[0] = 2'd0; role[1] = 2'd1; role[2] = 2'd2; role[3] = 2'd2;
            ev[0] = 0; ev[1] = 0; ev[2] = 0; ev[3] = 0; wdt = 0; lsb = 0;
            od = 0; od[1] = 1; od[3] = 1;
            p0e[0] = P; p0e[1] = P; p0e[2] = P; p0e[3] = P;
            for (c = 0; c < 256; c = c + 1) begin
                for (o = 0; o < 16; o = o + 1) begin
                    ops = c; pre_ops = 0; has_dat = 0;
                    for (q = 0; q < 4; q = q + 1) begin
                        if (ops[2*q +: 2] == 2'd1) pre_ops[2*q +: 2] = 2'd2;      // C0 <- start from 1
                        if (ops[2*q +: 2] == 2'd2) pre_ops[2*q +: 2] = 2'd1;      // C1 <- start from 0
                        if (ops[2*q +: 2] == 2'd3) has_dat = 1;
                    end
                    img[0] = lane_field(pre_ops, o) | (1 << F_OMODE);            // tsel P0, obs=full
                    img[1] = lane_field(ops, o) | (1 << F_OMODE) | (has_dat << F_SHIFT);
                    img[1] = img[1] | (rb << F_RB);
                    img[2] = 8 << F_CTL;                                          // halt
                    write_image(3);
                    run = 1;
                    repeat (3 * (P + FL) + 12) @(negedge clk);
                    if (err_count != 0 || contention != 0 || (halted & run_mask) != run_mask) fails = fails + 1;
                end
            end
        end
    endtask

    // N15: independent reference SPI controller on lanes cs/sck/mosi (open drain
    // with pull-ups), any mode, MSB first, H cycles per SCK half period; miso
    // is sampled on the mode's sample edge.
    task ref_spi(input [1:0] md, input [7:0] mo, input integer H, output [7:0] mi);
        integer t;
        begin
            ext_pull[1] = ~md[1]; ext_pull[2] = 0;             // SCK idles at CPOL
            repeat (H) @(negedge clk);
            ext_pull[0] = 1;                                   // CS low
            if (!md[0]) ext_pull[2] = ~mo[7];
            repeat (H) @(negedge clk);
            for (t = 7; t >= 0; t = t - 1) begin
                ext_pull[1] = md[1];                           // leading edge
                if (md[0]) ext_pull[2] = ~mo[t]; else mi[t] = bus[3];
                repeat (H) @(negedge clk);
                ext_pull[1] = ~md[1];                          // trailing edge
                if (md[0]) mi[t] = bus[3]; else if (t > 0) ext_pull[2] = ~mo[t - 1];
                repeat (H) @(negedge clk);
            end
            ext_pull[0] = 0; ext_pull[2] = 0;                  // CS high
            repeat (4 * H) @(negedge clk);
        end
    endtask

    task sniff_start(input [1:0] md);
        begin sn_mode = md; sn_n = 0; sn_bad = 0; sn_bits = 0; sn_on = 1; end
    endtask


    // ---------------- N16: USB-shaped NRZI on a differential pair ----------------
    // Watches lanes dp=0, dm=1 while usb_on: counts SE1 (both pins high, never
    // legal) and SE0 cycles (both low: end of packet).
    reg usb_on = 0;
    integer usb_se1 = 0, usb_se0 = 0;
    always @(posedge clk) if (usb_on) begin
        if (bus[0] && bus[1] && lane_oe[1:0] == 2'b11) usb_se1 = usb_se1 + 1;   // while engine 0 drives
        if (!bus[0] && !bus[1]) usb_se0 = usb_se0 + 1;
    end
    // Independent reference talker: its own NRZI encoder (USB rule: 0 = change
    // level, 1 = hold), K start, bytes LSB first with no gaps, SE0 SE0 J end.
    // Drives the pins through ext_pull only (dp, and dm = not dp); bitlen in cycles.
    reg ru_lvl;
    task ru_set(input l); begin ru_lvl = l; ext_pull[0] = ~l; ext_pull[1] = l; end endtask
    task ref_usb(input [23:0] bytes, input integer bitlen, input bad_eop);
        integer t;
        begin
            ru_set(1); repeat (3 * bitlen) @(negedge clk);                  // idle J
            ru_set(0); repeat (bitlen) @(negedge clk);                      // K
            for (t = 0; t < 24; t = t + 1) begin
                if (!bytes[t]) ru_set(~ru_lvl);
                repeat (bitlen) @(negedge clk);
            end
            if (bad_eop) ru_set(1); else begin ext_pull[0] = 1; ext_pull[1] = 1; end   // SE0 (or J)
            repeat (2 * bitlen) @(negedge clk);
            ru_set(1); repeat (4 * bitlen) @(negedge clk);                  // J, idle
        end
    endtask

    // ---------------- USB low speed: engine bit stuffing + CRC16 (Dec 20) ----------------
    // CRC-16/USB as the spec writes it (reflected poly 0xA001, init 0xFFFF, bits LSB
    // first, sent inverted, LSB first), independent of the engine's MSB-first LFSR.
    function [15:0] ref_crc16(input [15:0] d);       // the two data bytes, d[7:0] first
        integer t; reg [15:0] c; reg x;
        begin
            c = 16'hFFFF;
            for (t = 0; t < 16; t = t + 1) begin
                x = c[0] ^ d[t]; c = c >> 1; if (x) c = c ^ 16'hA001;
            end
            ref_crc16 = ~c;
        end
    endfunction
    // Reference line for SYNC, PID, 2 data bytes, CRC16: the bits in send order, with a
    // stuffed 0 after every six 1s unless no_stuff. ul_bits[0] goes first.
    reg [127:0] ul_bits; integer ul_n;
    task ref_usb_ls_bits(input [7:0] pid, input [15:0] d, input [15:0] crc_flip, input no_stuff);
        reg [47:0] raw; reg [15:0] c; integer t, ones;
        begin
            c = ref_crc16(d) ^ crc_flip;
            raw = {c, d, pid, 8'h80};
            ul_bits = 0; ul_n = 0; ones = 0;
            for (t = 0; t < 48; t = t + 1) begin
                ul_bits[ul_n] = raw[t]; ul_n = ul_n + 1;
                ones = raw[t] ? ones + 1 : 0;
                if (ones == 6 && !no_stuff) begin ul_bits[ul_n] = 1'b0; ul_n = ul_n + 1; ones = 0; end
            end
        end
    endtask
    // Reference talker for that line: NRZI (0 = change level), then SE0 SE0 J.
    task ref_usb_ls_send(input integer bitlen);
        integer t;
        begin
            ru_set(1); repeat (3 * bitlen) @(negedge clk);
            for (t = 0; t < ul_n; t = t + 1) begin
                if (!ul_bits[t]) ru_set(~ru_lvl);
                repeat (bitlen) @(negedge clk);
            end
            ext_pull[0] = 1; ext_pull[1] = 1; repeat (2 * bitlen) @(negedge clk);   // SE0
            ru_set(1); repeat (4 * bitlen) @(negedge clk);
            ext_pull[0] = 0; ext_pull[1] = 0;
        end
    endtask
    // Reference listener: waits for the first K on the pins, samples each bit in its
    // middle, NRZI-decodes, removes stuffed bits (a 1 after six 1s is an error) until SE0,
    // and checks SYNC, PID, data and the CRC16 against ref_crc16.
    integer ul_stuffed, ul_got, ul_bad;
    task ref_usb_ls_listen(input integer bitlen, input [7:0] pid, input [15:0] d);
        reg [47:0] got; reg prev, b; integer ones, guard;
        begin
            got = 0; ul_got = 0; ul_stuffed = 0; ul_bad = 0; ones = 0; prev = 1'b1; guard = 0;
            while (!(bus[0] == 1'b0 && bus[1] == 1'b1)) @(posedge clk);
            repeat (bitlen / 2) @(posedge clk);
            while (!(bus[0] == 1'b0 && bus[1] == 1'b0) && guard < 100) begin
                if (bus[0] == bus[1]) ul_bad = ul_bad + 1;          // SE1 inside a packet
                b = (bus[0] == prev); prev = bus[0];
                if (ones == 6) begin
                    if (b) ul_bad = ul_bad + 1; else ul_stuffed = ul_stuffed + 1;
                    ones = 0;
                end else begin
                    if (ul_got < 48) got[ul_got] = b;
                    ul_got = ul_got + 1; ones = b ? ones + 1 : 0;
                end
                guard = guard + 1;
                repeat (bitlen) @(posedge clk);
            end
            if (ul_got != 48 || got[7:0] != 8'h80 || got[15:8] != pid || got[31:16] != d ||
                got[47:32] != ref_crc16(d))
                ul_bad = ul_bad + 1;
        end
    endtask

    // ---------------- idea 2: edge-timing probe on bus lane 0 ----------------
    reg         probe_clr = 0;
    wire [7:0]  probe_edges;
    wire [15:0] probe_gap;
    protoemu_probe probe (.clk(clk), .rst_n(rst_n), .clear(probe_clr), .line(bus[0]),
        .edges(probe_edges), .min_gap(probe_gap));

    // ---------------- independent I2C target (ACKs every byte) ----------------
    // scl = bus lane 0, sda = bus lane 1. After a START it counts SCL rises; it
    // pulls SDA low from the SCL fall after the 8th rise to the SCL fall after the
    // 9th (the ACK bit), for every byte, until a STOP.
    reg i2c_tgt = 0, it_act = 0, it_scl_q = 1, it_sda_q = 1;
    integer it_bits = 0;
    always @(posedge clk) begin
        if (i2c_tgt) begin
            if (it_scl_q && bus[0] && it_sda_q && !bus[1] && !ext_pull[1]) begin it_act = 1; it_bits = 0; end
            else if (it_scl_q && bus[0] && !it_sda_q && bus[1]) begin it_act = 0; ext_pull[1] = 0; end
            else if (it_act) begin
                if (!it_scl_q && bus[0]) it_bits = it_bits + 1;
                if (it_scl_q && !bus[0]) begin
                    if (it_bits == 8) ext_pull[1] = 1;
                    else if (it_bits == 9) begin ext_pull[1] = 0; it_bits = 0; end
                end
            end
        end
        it_scl_q = bus[0]; it_sda_q = bus[1];
    end

    integer gsel, gbest, L, nedit, e;
    reg [7:0] ckeep [0:3];
    integer fails_a, fails_b, nb, P, bl, m, sn_wrong;
    reg [23:0] ub;
    reg [7:0] rb_got;
    reg [7:0] b;

    initial begin
        if ($test$plusargs("dump")) begin $dumpfile("tb_selfcheck.fst"); $dumpvars(0, tb_selfcheck); end

        // ---- UART 8N1, fixed data ----
        load("programs/uart.mem", UART_ROWS, UART_OD, UART_LSB, UART_EV_A, UART_EV_B, UART_EV_M, 16'd9);
        run = 1;
        push(0, 8'h55); push(0, 8'hA3); push(0, 8'h00);
        repeat (1500) @(negedge clk);
        expect_clean("uart", 8'd3);
        exp_q[0] = 8'h55; exp_q[1] = 8'hA3; exp_q[2] = 8'h00;
        expect_rx(1, "uart B", 3); expect_rx(2, "uart MON", 3);
        $display("ok  uart: B and MON received 55 a3 00, no errors");

        // ---- UART, random data and periods ----
        for (n = 0; n < 4; n = n + 1) begin
            P = 7 + ({$random(seed)} % 24);
            load("programs/uart.mem", UART_ROWS, UART_OD, UART_LSB, UART_EV_A, UART_EV_B, UART_EV_M, P);
            run = 1;
            for (j = 0; j < 5; j = j + 1) begin exp_q[j] = $random(seed); push(0, exp_q[j]); end
            repeat (5 * 12 * (P + FL) + 200) @(negedge clk);
            expect_clean("uart random", 8'd5);
            expect_rx(1, "uart random B", 5); expect_rx(2, "uart random MON", 5);
        end
        $display("ok  uart: 4 random periods x 5 random bytes");

        // ---- UART from an independent reference talker, +-2.5% bit length ----
        for (n = 0; n < 2; n = n + 1) begin
            load("programs/uart.mem", UART_ROWS, UART_OD, UART_LSB, UART_EV_A, UART_EV_B, UART_EV_M, 40 - FL);   // bit = P0 + FL = 40
            role[0] = 2'd2;                                  // no engine talks: the testbench does
            run = 1;
            repeat (60) @(negedge clk);                      // line idle before the first frame
            bl = (n == 0) ? 41 : 39;                         // nominal 40 = P0 + FL
            for (j = 0; j < 4; j = j + 1) begin exp_q[j] = $random(seed); ref_uart(exp_q[j], bl, 1); end
            repeat (100) @(negedge clk);
            expect_clean("uart ref", 8'd4);
            expect_rx(1, "uart ref B", 4);
        end
        $display("ok  uart: reference talker at +2.5%% and -2.5%% received");

        // ---- broken: bad stop bit, flagged at the stop row, then recovers ----
        load("programs/uart.mem", UART_ROWS, UART_OD, UART_LSB, UART_EV_A, UART_EV_B, UART_EV_M, 40 - FL);   // bit = P0 + FL = 40
        role[0] = 2'd2;
        run = 1;
        repeat (60) @(negedge clk);
        ref_uart(8'h41, 40, 0);                              // stop bit low
        repeat (120) @(negedge clk);
        ref_uart(8'h42, 40, 1); ref_uart(8'h43, 40, 1);
        repeat (100) @(negedge clk);
        expect_err(1, "bad stop B", 2'd1, 8'd3, 3'd0);
        expect_err(2, "bad stop MON", 2'd1, 8'd3, 3'd0);
        if (errc(1) != 1 || frames(1) != 2) fail("bad stop: expected exactly 1 error and 2 good frames");
        exp_q[0] = 8'h42; exp_q[1] = 8'h43;
        expect_rx(1, "bad stop B", 2); expect_rx(2, "bad stop MON", 2);
        $display("ok  uart: bad stop bit flagged at the stop row (pc 3, lane 0), then 42 43 received");

        // ---- broken: start glitch rejected at the start row ----
        load("programs/uart.mem", UART_ROWS, UART_OD, UART_LSB, UART_EV_A, UART_EV_B, UART_EV_M, 40 - FL);   // bit = P0 + FL = 40
        role[0] = 2'd2;
        run = 1;
        repeat (30) @(negedge clk);
        ext_pull[0] = 1; repeat (10) @(negedge clk); ext_pull[0] = 0;
        repeat (120) @(negedge clk);
        ref_uart(8'h99, 40, 1);
        repeat (100) @(negedge clk);
        expect_err(1, "glitch", 2'd1, 8'd1, 3'd0);
        exp_q[0] = 8'h99; expect_rx(1, "glitch B", 1);
        $display("ok  uart: start glitch flagged at the start row, then 99 received");

        // ---- SPI mode 0 full duplex, fixed and random ----
        load("programs/spi_mode0.mem", SPI_MODE0_ROWS, SPI_MODE0_OD, SPI_MODE0_LSB, SPI_MODE0_EV_A,
             SPI_MODE0_EV_B, SPI_MODE0_EV_M, 16'd9);
        push(1, 8'h11); push(1, 8'hEE); push(0, 8'h5A); push(0, 8'hC3);
        run = 1;
        repeat (1500) @(negedge clk);
        expect_clean("spi", 8'd2);
        exp_q[0] = 8'h5A; exp_q[1] = 8'hC3; expect_rx(1, "spi B", 2);
        exp_q[0] = 8'h11; exp_q[1] = 8'hEE; expect_rx(0, "spi A", 2);
        exp_q[0] = 8'h5A; exp_q[1] = 8'h11; exp_q[2] = 8'hC3; exp_q[3] = 8'hEE; expect_rx(2, "spi MON", 4);
        for (n = 0; n < 3; n = n + 1) begin
            P = 9 + ({$random(seed)} % 12);
            load("programs/spi_mode0.mem", SPI_MODE0_ROWS, SPI_MODE0_OD, SPI_MODE0_LSB, SPI_MODE0_EV_A,
                 SPI_MODE0_EV_B, SPI_MODE0_EV_M, P);
            for (j = 0; j < 3; j = j + 1) begin
                exp_q[j] = $random(seed); exp_q[8 + j] = $random(seed);
                push(0, exp_q[j]); push(1, exp_q[8 + j]);
            end
            run = 1;
            repeat (3 * 22 * (P + FL) + 300) @(negedge clk);
            expect_clean("spi random", 8'd3);
            expect_rx(1, "spi random B", 3);
            for (j = 0; j < 3; j = j + 1) exp_q[j] = exp_q[8 + j];
            expect_rx(0, "spi random A", 3);
        end
        $display("ok  spi: full duplex, fixed and 3 random periods x 3 random byte pairs, MON saw both");

        // ---- broken: SPI clock stops mid-byte -> watchdog; CS released mid-byte -> mismatch ----
        load("programs/spi_mode0.mem", SPI_MODE0_ROWS, SPI_MODE0_OD, SPI_MODE0_LSB, SPI_MODE0_EV_A,
             SPI_MODE0_EV_B, SPI_MODE0_EV_M, 16'd9);
        role[0] = 2'd2; wdt = 16'd200;                       // the testbench is the controller
        push(1, 8'h77);
        run = 1;
        ext_pull[1] = 1; repeat (40) @(negedge clk);         // SCK idles low
        ext_pull[0] = 1; repeat (400) @(negedge clk);        // CS low, then no clock at all
        expect_err(1, "sck stall", 2'd2, 8'd4, 3'd1);
        load("programs/spi_mode0.mem", SPI_MODE0_ROWS, SPI_MODE0_OD, SPI_MODE0_LSB, SPI_MODE0_EV_A,
             SPI_MODE0_EV_B, SPI_MODE0_EV_M, 16'd9);
        role[0] = 2'd2;
        push(1, 8'h77);
        run = 1;
        ext_pull[1] = 1; repeat (40) @(negedge clk);
        ext_pull[0] = 1; repeat (30) @(negedge clk);
        for (j = 0; j < 3; j = j + 1) begin                  // three SCK pulses
            ext_pull[1] = 0; repeat (15) @(negedge clk); ext_pull[1] = 1; repeat (15) @(negedge clk);
        end
        ext_pull[0] = 0;                                     // CS released mid-byte, clock keeps going
        for (j = 0; j < 2; j = j + 1) begin
            ext_pull[1] = 0; repeat (15) @(negedge clk); ext_pull[1] = 1; repeat (15) @(negedge clk);
        end
        repeat (50) @(negedge clk);
        if (!err_latched[1] || err_code[3:2] != 2'd1 || err_lane[5:3] != 3'd0)
            fail("spi cs released mid-byte not flagged on lane 0");
        if (!rx_empty[1]) fail("spi cs released mid-byte: a byte was stored anyway");
        $display("ok  spi: stopped clock timed out at the rise row; CS released mid-byte flagged");

        // ---- N15: SPI modes 0-3 from two programs + the SCK polarity bit ----
        // Engine A talks to engine B, MON watches; the independent sniffer decodes
        // the pins in the mode under test and must see exactly the bytes sent.
        for (m = 0; m < 4; m = m + 1) begin
            P = 9 + ({$random(seed)} % 10);
            if (m % 2) load("programs/spi_mode1.mem", SPI_MODE1_ROWS, SPI_MODE1_OD, SPI_MODE1_LSB,
                            SPI_MODE1_EV_A, SPI_MODE1_EV_B, SPI_MODE1_EV_M, P);
            else       load("programs/spi_mode0.mem", SPI_MODE0_ROWS, SPI_MODE0_OD, SPI_MODE0_LSB,
                            SPI_MODE0_EV_A, SPI_MODE0_EV_B, SPI_MODE0_EV_M, P);
            inv = (m >= 2) ? 4'b0010 : 4'b0000;               // CPOL = polarity of the SCK lane
            for (j = 0; j < 3; j = j + 1) begin
                exp_q[j] = $random(seed); exp_q[8 + j] = $random(seed);
                push(0, exp_q[j]); push(1, exp_q[8 + j]);
            end
            for (j = 0; j < 3; j = j + 1) begin exp_q[16 + 2*j] = exp_q[j]; exp_q[17 + 2*j] = exp_q[8 + j]; end
            sniff_start(m);
            run = 1;
            repeat (3 * 22 * (P + FL) + 300) @(negedge clk);
            sn_on = 0;
            if (bus[1] !== m[1]) begin $display("FAIL spi mode %0d: SCK idles at %b", m, bus[1]); $fatal(1); end
            expect_clean("spi modes", 8'd3);
            if (sn_bad != 0 || sn_n != 6) begin
                $display("FAIL spi mode %0d: sniffer bad=%0d bytes=%0d", m, sn_bad, sn_n); $fatal(1);
            end
            for (j = 0; j < 6; j = j + 1)
                if (sn_q[j] !== exp_q[16 + j]) begin
                    $display("FAIL spi mode %0d: sniffer byte %0d = %02h, expected %02h", m, j, sn_q[j], exp_q[16 + j]);
                    $fatal(1);
                end
            for (j = 0; j < 6; j = j + 1) exp_q[32 + j] = exp_q[16 + j];
            expect_rx(1, "spi modes B", 3);
            for (j = 0; j < 3; j = j + 1) exp_q[j] = exp_q[8 + j];
            expect_rx(0, "spi modes A", 3);
            for (j = 0; j < 6; j = j + 1) exp_q[j] = exp_q[32 + j];
            expect_rx(2, "spi modes MON", 6);
        end
        // control: the sniffer is not fooled; mode-1 traffic decoded as mode 0 disagrees
        load("programs/spi_mode1.mem", SPI_MODE1_ROWS, SPI_MODE1_OD, SPI_MODE1_LSB,
             SPI_MODE1_EV_A, SPI_MODE1_EV_B, SPI_MODE1_EV_M, 16'd11);
        push(0, 8'h96); push(1, 8'h3C);
        sniff_start(2'd0);
        run = 1;
        repeat (22 * (11 + FL) + 300) @(negedge clk);
        sn_on = 0;
        sn_wrong = (sn_bad != 0) || (sn_n != 2) || (sn_q[0] !== 8'h96) || (sn_q[1] !== 8'h3C);
        if (!sn_wrong) fail("spi control: mode-1 traffic decoded cleanly as mode 0");
        $display("ok  spi N15: modes 0-3 from 2 programs + SCK polarity, A/B/MON and the pin sniffer agree");

        // ---- N15: independent reference controller in every mode -> engine B (peripheral), MON x2 ----
        for (m = 0; m < 4; m = m + 1) begin
            P = 9 + ({$random(seed)} % 10);
            if (m % 2) load("programs/spi_mode1.mem", SPI_MODE1_ROWS, SPI_MODE1_OD, SPI_MODE1_LSB,
                            SPI_MODE1_EV_A, SPI_MODE1_EV_B, SPI_MODE1_EV_M, P);
            else       load("programs/spi_mode0.mem", SPI_MODE0_ROWS, SPI_MODE0_OD, SPI_MODE0_LSB,
                            SPI_MODE0_EV_A, SPI_MODE0_EV_B, SPI_MODE0_EV_M, P);
            inv = (m >= 2) ? 4'b0010 : 4'b0000;
            role[0] = 2'd2;                                    // the testbench is the controller
            for (j = 0; j < 2; j = j + 1) begin
                exp_q[j] = $random(seed); exp_q[8 + j] = $random(seed); push(1, exp_q[8 + j]);
            end
            run = 1;
            repeat (20) @(negedge clk);
            for (j = 0; j < 2; j = j + 1) begin
                ref_spi(m, exp_q[j], P + FL + 2, rb_got);
                if (rb_got !== exp_q[8 + j]) begin
                    $display("FAIL spi ref mode %0d: controller read %02h, B sent %02h", m, rb_got, exp_q[8 + j]);
                    $fatal(1);
                end
            end
            expect_clean("spi ref", 8'd2);
            for (j = 0; j < 2; j = j + 1) begin exp_q[16 + 2*j] = exp_q[j]; exp_q[17 + 2*j] = exp_q[8 + j]; end
            expect_rx(1, "spi ref B", 2);
            for (j = 0; j < 4; j = j + 1) exp_q[j] = exp_q[16 + j];
            expect_rx(0, "spi ref MON0", 4);
            expect_rx(2, "spi ref MON2", 4);
        end
        $display("ok  spi N15: reference controller in modes 0-3 <-> engine B, both MONs decoded both directions");

        // ---- I2C write with ACK, fixed and random ----
        load("programs/i2c_write.mem", I2C_WRITE_ROWS, I2C_WRITE_OD, I2C_WRITE_LSB, I2C_WRITE_EV_A,
             I2C_WRITE_EV_B, I2C_WRITE_EV_M, 16'd9);
        push(0, 8'hA0); push(0, 8'h3C);
        run = 1;
        repeat (2000) @(negedge clk);
        expect_clean("i2c", 8'd1);
        exp_q[0] = 8'hA0; exp_q[1] = 8'h3C; expect_rx(1, "i2c B", 2); expect_rx(2, "i2c MON", 2);
        for (n = 0; n < 3; n = n + 1) begin
            P = 9 + ({$random(seed)} % 12);
            load("programs/i2c_write.mem", I2C_WRITE_ROWS, I2C_WRITE_OD, I2C_WRITE_LSB, I2C_WRITE_EV_A,
                 I2C_WRITE_EV_B, I2C_WRITE_EV_M, P);
            exp_q[0] = $random(seed); exp_q[1] = $random(seed);
            push(0, exp_q[0]); push(0, exp_q[1]);
            run = 1;
            repeat (45 * (P + FL) + 400) @(negedge clk);
            expect_clean("i2c random", 8'd1);
            expect_rx(1, "i2c random B", 2); expect_rx(2, "i2c random MON", 2);
        end
        $display("ok  i2c: write with ACK, fixed and 3 random periods/bytes, MON checked framing");

        // ---- broken: no target, every byte NACKed ----
        load("programs/i2c_write.mem", I2C_WRITE_ROWS, I2C_WRITE_OD, I2C_WRITE_LSB, I2C_WRITE_EV_A,
             I2C_WRITE_EV_B, I2C_WRITE_EV_M, 16'd9);
        role[1] = 2'd2;
        push(0, 8'hA0); push(0, 8'h12);
        run = 1;
        repeat (2000) @(negedge clk);
        if (errc(0) != 2) begin
            $display("FAIL i2c-nack: controller err_count %0d, expected 2 (one per NACKed byte)", errc(0)); $fatal(1);
        end
        $display("ok  i2c: no target -> exactly one error per NACKed byte");

        // ---- detector: one image, three MON engines at three baud guesses ----
        load("programs/uart.mem", UART_ROWS, UART_OD, UART_LSB, UART_EV_A, UART_EV_B, UART_EV_M, 16'd9);
        role[0] = 2'd2; role[1] = 2'd2; role[2] = 2'd2;
        p0e[0] = 12 - FL; p0e[1] = 24 - FL; p0e[2] = 48 - FL;
        wdt = 16'd3000;
        run = 1;
        repeat (60) @(negedge clk);
        ref_uart(8'h55, 24, 1); ref_uart(8'h0F, 24, 1); ref_uart(8'hC3, 24, 1);
        ref_uart(8'h81, 24, 1); ref_uart(8'h3C, 24, 1);
        repeat (200) @(negedge clk);
        if (errc(1) != 0 || frames(1) != 5) fail("detector: the right guess did not score 5 clean frames");
        if ((errc(0) == 0 && frames(0) == 5) || (errc(2) == 0 && frames(2) == 5))
            fail("detector: a wrong guess also scored clean");
        $display("ok  detector: only the engine at the right baud scored 5 clean frames (others %0d/%0d errs)",
                 errc(0), errc(2));

`ifndef LAB_C
        // ---- N14 (lab-b): long stream, listener clock off by +-4% ----
        for (n = 0; n < 2; n = n + 1) begin
            load("programs/stream.mem", STREAM_ROWS, STREAM_OD, STREAM_LSB, STREAM_EV_A, STREAM_EV_B,
                 STREAM_EV_M, 16'd100);
            p0e[1] = (n == 0) ? 16'd104 : 16'd96; role[2] = 2'd1;
            p0e[2] = p0e[1];
            run = 1;
            for (j = 0; j < 8; j = j + 1) begin exp_q[j] = $random(seed); push(0, exp_q[j]); end
            repeat (8 * 9 * (100 + FL) + 400) @(negedge clk);
            if (errc(1) != 0) fail("n14: tracking listener raised an error");
            for (j = 0; j < 7; j = j + 1) begin
                if (rx_empty[1] || rx_data[15:8] !== exp_q[j]) begin
                    $display("FAIL n14: tracking listener byte %0d wrong at %0s4%%", j, n ? "-" : "+"); $fatal(1);
                end
                rx_rd = 3'b110; @(negedge clk); rx_rd = 0;
            end
            // same stream, same mismatch, fixed-timing listener: must lose the data
            load("programs/stream_full.mem", STREAM_FULL_ROWS, STREAM_FULL_OD, STREAM_FULL_LSB,
                 STREAM_FULL_EV_A, STREAM_FULL_EV_B, STREAM_FULL_EV_M, 16'd100);
            p0e[1] = (n == 0) ? 16'd104 : 16'd96;
            run = 1;
            for (j = 0; j < 8; j = j + 1) push(0, exp_q[j]);
            repeat (8 * 9 * (100 + FL) + 400) @(negedge clk);
            nb = 0;
            for (j = 0; j < 7; j = j + 1) begin
                if (rx_empty[1] || rx_data[15:8] !== exp_q[j]) nb = nb + 1;
                rx_rd = 3'b010; @(negedge clk); rx_rd = 0;
            end
            if (nb == 0) fail("n14: the fixed-timing listener also decoded the stream (no benefit shown)");
        end
        $display("ok  n14: obs=track decodes a 64-bit stream at +4%% and -4%% clock mismatch; fixed timing fails");

        // ---- N16 (lab-b): NRZI data lanes, USB-shaped packets on a differential pair ----
        // (a) engine A talks, B listens with its clock 4% off (both signs), MON at nominal
        for (n = 0; n < 2; n = n + 1) begin
            load("programs/usb_nrzi.mem", USB_NRZI_ROWS, USB_NRZI_OD, USB_NRZI_LSB, USB_NRZI_EV_A,
                 USB_NRZI_EV_B, USB_NRZI_EV_M, 16'd100);
            nrzi = 4'b0011; inv = 4'b0010;                 // dp, dm NRZI; dm inverted (N15)
            p0e[1] = (n == 0) ? 16'd104 : 16'd96;
            usb_se1 = 0; usb_se0 = 0; usb_on = 1;
            run = 1;
            for (j = 0; j < 6; j = j + 1) begin exp_q[j] = $random(seed); push(0, exp_q[j]); end
            repeat (2 * (3 * (8 * (100 + FL + 4) + 3 * (FL + 1)) + 5 * (100 + FL)) + 600) @(negedge clk);
            usb_on = 0;
            expect_clean("n16 round trip", 6);
            expect_rx(1, "n16 B", 6);
            expect_rx(2, "n16 MON", 6);
            if (usb_se1 != 0) fail("n16: SE1 on the pair (dm is not the inverse of dp)");
            if (usb_se0 < 2 * 180) fail("n16: end-of-packet SE0 missing");
        end
        $display("ok  n16: NRZI pair A->B at +4%% and -4%% clock and MON: 2 packets x 3 bytes, no SE1, EOP seen");
        // (b) independent reference talker (own NRZI encoder, no gaps, +-3% bit length);
        //     B and engine 0 decode with NRZI on; MON has NRZI off as a control and must not
        for (n = 0; n < 2; n = n + 1) begin
            load("programs/usb_nrzi.mem", USB_NRZI_ROWS, USB_NRZI_OD, USB_NRZI_LSB, USB_NRZI_EV_A,
                 USB_NRZI_EV_B, USB_NRZI_EV_M, 16'd100);
            nrzi = 4'b0011; inv = 4'b0010; nrzi_mon = 0;
            role[0] = 2'd2; ev[0] = USB_NRZI_EV_M;       // engine 0 is a second listener here
            // a bit row lasts P + FL cycles (fetch), so P = nominal bit time - FL
            p0e[0] = 100 - FL; p0e[1] = 100 - FL; p0e[2] = 100 - FL;
            run = 1;
            for (m = 0; m < 4; m = m + 1) begin
                ub = {$random(seed)} & 24'hFFFFFF;
                if (m == 0) ub = 24'h000000;                // all transitions
                if (m == 1) ub = 24'h7E7E7E;                // six-bit runs of holds
                exp_q[m*3] = ub[7:0]; exp_q[m*3 + 1] = ub[15:8]; exp_q[m*3 + 2] = ub[23:16];
                ref_usb(ub, (n == 0) ? 97 : 103, 0);
            end
            if (errc(0) != 0 || errc(1) != 0) begin
                $display("FAIL n16 ref at %0d cycles/bit: errs %0d/%0d, B code %0d pc %0d lane %0d, eng0 code %0d pc %0d lane %0d", (n == 0) ? 97 : 103,
                         errc(0), errc(1), err_code[3:2], err_pc[15:8], err_lane[5:3], err_code[1:0], err_pc[7:0], err_lane[2:0]);
                $fatal(1);
            end
            expect_rx(1, "n16 ref B", 12);
            expect_rx(0, "n16 ref eng0", 12);
            nb = 0;
            for (j = 0; j < 12; j = j + 1) begin
                if (!rx_empty[2] && rx_data[23:16] !== exp_q[j]) nb = nb + 1;
                if (!rx_empty[2]) begin rx_rd = 3'b100; @(negedge clk); rx_rd = 0; end
            end
            if (nb == 0) fail("n16 ref: the NRZ (non-NRZI) control decoded the NRZI bytes");
        end
        $display("ok  n16: independent NRZI talker at 97 and 103 cycles/bit decoded by B and a 2nd listener; NRZ control fails");
        // (c) broken end of packet (J where SE0 belongs): flagged at eop1, lane dp
        load("programs/usb_nrzi.mem", USB_NRZI_ROWS, USB_NRZI_OD, USB_NRZI_LSB, USB_NRZI_EV_A,
             USB_NRZI_EV_B, USB_NRZI_EV_M, 16'd100);
        nrzi = 4'b0011; inv = 4'b0010; role[0] = 2'd2; ev[0] = USB_NRZI_EV_M;
        p0e[0] = 100 - FL; p0e[1] = 100 - FL; p0e[2] = 100 - FL;
        run = 1;
        ref_usb(24'hA5C30F, 100, 1);
        expect_err(1, "n16 bad EOP", 2'd1, 8'd5, 3'd0);
        $display("ok  n16: a J in place of SE0 is flagged at the eop1 row on lane dp");
        // ---- USB low speed with the engine's helpers (usb_ls.pasm, Dec 20): register 15 bit 4
        // bit stuffing, bit 5 CRC16. (a) A sends SYNC, PID and 2 data bytes; the engine stuffs
        // and appends the CRC16. An independent reference listener decodes the pins (NRZI,
        // unstuffing, CRC-16/USB); B and MON store PID and data and check the CRC on chip.
        for (m = 0; m < 4; m = m + 1) begin
            load("programs/usb_ls.mem", USB_LS_ROWS, USB_LS_OD, USB_LS_LSB, USB_LS_EV_A,
                 USB_LS_EV_B, USB_LS_EV_M, 16'd30 - FL);
            nrzi = 4'b0011; inv = 4'b0010; usbc = 2'b11;
            usb_se1 = 0; usb_on = 1;
            ub = {$random(seed)} & 24'hFFFFFF;
            if (m == 0) ub = 24'h7FFFC3;                   // DATA0, 0xFF 0x7F: stuffing in data and CRC
            if (m == 1) ub = 24'hFFFF4B;                   // DATA1, 0xFF 0xFF
            if (m >= 2) ub[7:0] = (m == 2) ? 8'hC3 : 8'h4B;
            exp_q[0] = ub[7:0]; exp_q[1] = ub[15:8]; exp_q[2] = ub[23:16];
            run = 1;
            push(0, 8'h80); push(0, ub[7:0]); push(0, ub[15:8]); push(0, ub[23:16]);
            fork
                ref_usb_ls_listen(30, ub[7:0], ub[23:8]);
                repeat (80 * 30) @(negedge clk);
            join
            usb_on = 0;
            if (ul_bad != 0) begin
                $display("FAIL usb_ls %06h: reference listener got %0d bits, %0d stuffed, %0d faults", ub, ul_got, ul_stuffed, ul_bad);
                $fatal(1);
            end
            if (m < 2 && ul_stuffed < 2) fail("usb_ls: test data did not cause stuffing");
            if (usb_se1 != 0) fail("usb_ls: SE1 on the pair");
            expect_clean("usb_ls send", 1);
            expect_rx(1, "usb_ls B", 3);
            expect_rx(2, "usb_ls MON", 3);
        end
        $display("ok  usb_ls: engine-made stuffing + CRC16 on 4 packets matches an independent decoder; B and MON clean");
        // (b) independent reference talker at -3% and +3% bit time: a good packet is stored
        //     clean; a flipped CRC bit is caught at eop1 (lane 7 = CRC); a missing stuffed bit
        //     is caught in the stuff slot on lane dp. Engine 0 is a second listener.
        for (n = 0; n < 6; n = n + 1) begin
            load("programs/usb_ls.mem", USB_LS_ROWS, USB_LS_OD, USB_LS_LSB, USB_LS_EV_A,
                 USB_LS_EV_B, USB_LS_EV_M, 16'd30 - FL);
            nrzi = 4'b0011; inv = 4'b0010; usbc = 2'b11;
            role[0] = 2'd2; ev[0] = USB_LS_EV_M;
            run = 1;
            ref_usb_ls_bits(8'h4B, 16'h3FFE, (n / 2 == 1) ? 16'h0008 : 16'h0000, n / 2 == 2);
            ref_usb_ls_send((n % 2 == 0) ? 29 : 31);
            repeat (200) @(negedge clk);
            if (n / 2 == 0) begin
                if (errc(0) != 0 || errc(1) != 0 || errc(2) != 0) begin
                    $display("FAIL usb_ls ref good: errs %0d/%0d/%0d, B code %0d pc %0d lane %0d", errc(0), errc(1), errc(2),
                             err_code[3:2], err_pc[15:8], err_lane[5:3]);
                    $fatal(1);
                end
                exp_q[0] = 8'h4B; exp_q[1] = 8'hFE; exp_q[2] = 8'h3F;
                expect_rx(1, "usb_ls ref B", 3);
                expect_rx(0, "usb_ls ref eng0", 3);
                expect_rx(2, "usb_ls ref MON", 3);
            end else if (n / 2 == 1) begin
                expect_err(1, "usb_ls bad CRC B", 2'd1, 8'd11, 3'd7);
                expect_err(2, "usb_ls bad CRC MON", 2'd1, 8'd11, 3'd7);
                if (errc(1) != 1) fail("usb_ls bad CRC: more than one error");
            end else begin
                if (!err_latched[1] || err_code[3:2] != 2'd1 || err_lane[5:3] != 3'd0 ||
                    err_pc[15:8] < 8'd6 || err_pc[15:8] > 8'd9) begin
                    $display("FAIL usb_ls no stuffing: B latched %0d code %0d pc %0d lane %0d", err_latched[1],
                             err_code[3:2], err_pc[15:8], err_lane[5:3]);
                    $fatal(1);
                end
            end
        end
        usbc = 2'b00;
        $display("ok  usb_ls: reference talker at 29 and 31 cycles/bit: good packet clean, bad CRC at eop1, missing stuff bit in a data row");
`endif

        // ================= idea 3: the interposer (edit rule on the bridge) =================
        // Engine 0 listens to a reference UART on bus lane 0, the bridge hands its bytes to
        // engine 1, which re-sends them on bus lane 1 with the edit applied; engine 2 checks
        // lane 1. Run 0: exact match 'A' -> 'Z'. Run 1: masked match, any byte 0x30-0x3F -> '#'.
        for (n = 0; n < 2; n = n + 1) begin
            load("programs/uart.mem", UART_ROWS, UART_OD, UART_LSB, UART_EV_A, UART_EV_B, UART_EV_M, 16'd30);
            role[0] = 2'd1; role[1] = 2'd0; role[2] = 2'd1;
            ev[0] = UART_EV_B; ev[1] = UART_EV_A; ev[2] = UART_EV_B;
            lshp = {3'd0, 3'd1, 3'd1, 3'd0};
            write_image(256);
            bridge = 4'b0001; edit_en = 1;
            if (n == 0) begin edit_m = 8'h41; edit_k = 8'hFF; edit_r = 8'h5A; end
            else        begin edit_m = 8'h30; edit_k = 8'hF0; edit_r = 8'h23; end
            run = 1;
            repeat (60) @(negedge clk);
            nedit = 0;
            for (j = 0; j < 12; j = j + 1) begin
                b = $random(seed);
                if (j % 3 == 0) b = (n == 0) ? 8'h41 : (8'h30 | (b & 8'h0F));   // every third byte matches
                if (((b ^ edit_m) & edit_k) == 0) begin exp_q[j] = edit_r; nedit = nedit + 1; end
                else exp_q[j] = b;
                ref_uart(b, 30 + FL, 1);
            end
            repeat (12 * 11 * (30 + FL) + 400) @(negedge clk);
            if (errc(0) != 0 || errc(1) != 0 || errc(2) != 0) fail("idea 3 interposer: error");
            expect_rx(2, "idea 3 interposer", 12);
            if (edit_cnt != nedit) begin
                $display("FAIL idea 3: edit count %0d, expected %0d", edit_cnt, nedit); $fatal(1);
            end
        end
        $display("ok  idea 3: interposer: engine 0 listens, the bridge edits ('A'->'Z', then 0x3? -> '#' by mask), engine 1 re-sends, engine 2 checks; 12 bytes x 2, edit count right");
        bridge = 0; edit_en = 0; lshp = 0;

        // idea 3, both directions at once (full-duplex interposer), no hardware change:
        // X -> Y: engine 0 listens on bus lane 0, bridge bit 0, engine 1 re-sends on lane 1.
        // Y -> X: engine 2 listens on lane 2, bridge bit 2, engine 3 re-sends on lane 3.
        // One edit rule ('A' -> 'Z') applies to both directions. All four engines are used.
        load("programs/uart.mem", UART_ROWS, UART_OD, UART_LSB, UART_EV_A, UART_EV_B, UART_EV_M, 16'd30);
        role[0] = 2'd1; role[1] = 2'd0; role[2] = 2'd1; role[3] = 2'd0;
        ev[0] = UART_EV_B; ev[1] = UART_EV_A; ev[2] = UART_EV_B; ev[3] = UART_EV_A;
        run_mask = 4'b1111; lshp = {3'd3, 3'd2, 3'd1, 3'd0};
        write_image(256);
        bridge = 4'b0101; edit_en = 1; edit_m = 8'h41; edit_k = 8'hFF; edit_r = 8'h5A;
        run = 1;
        repeat (60) @(negedge clk);
        nedit = 0;
        for (j = 0; j < 10; j = j + 1) begin
            dx_q[j] = (j % 3 == 0) ? 8'h41 : $random(seed);
            dy_q[j] = (j % 4 == 1) ? 8'h41 : $random(seed);
            if (dx_q[j] == 8'h41) nedit = nedit + 1;
            if (dy_q[j] == 8'h41) nedit = nedit + 1;
        end
        fork
            begin : dxs integer q; for (q = 0; q < 10; q = q + 1) uart_tx_l(0, dx_q[q], 30 + FL); end
            begin : dys integer q; repeat (17) @(negedge clk); for (q = 0; q < 10; q = q + 1) uart_tx_l(2, dy_q[q], 30 + FL); end
            begin : dxr integer q; reg [7:0] got; reg ok;
                for (q = 0; q < 10; q = q + 1) begin
                    uart_rx_l(1, 30 + FL, got, ok);
                    if (!ok || got !== ((dx_q[q] == 8'h41) ? 8'h5A : dx_q[q])) begin
                        $display("FAIL idea 3 duplex X->Y byte %0d: got %02h ok %b, sent %02h", q, got, ok, dx_q[q]); $fatal(1);
                    end
                end
            end
            begin : dyr integer q; reg [7:0] got; reg ok;
                for (q = 0; q < 10; q = q + 1) begin
                    uart_rx_l(3, 30 + FL, got, ok);
                    if (!ok || got !== ((dy_q[q] == 8'h41) ? 8'h5A : dy_q[q])) begin
                        $display("FAIL idea 3 duplex Y->X byte %0d: got %02h ok %b, sent %02h", q, got, ok, dy_q[q]); $fatal(1);
                    end
                end
            end
        join
        repeat (100) @(negedge clk);
        for (j = 0; j < 4; j = j + 1)
            if (errc(j) != 0) begin $display("FAIL idea 3 duplex: engine %0d err_count %0d", j, errc(j)); $fatal(1); end
        if (contention != 0) fail("idea 3 duplex: bus contention");
        if (edit_cnt != nedit) begin $display("FAIL idea 3 duplex: edit count %0d, expected %0d", edit_cnt, nedit); $fatal(1); end
        $display("ok  idea 3: full-duplex interposer: X->Y via engines 0->1 and Y->X via 2->3 at the same time, 10 bytes each way, 'A'->'Z' both ways, edit count %0d", edit_cnt);
        bridge = 0; edit_en = 0; lshp = 0;

        // ================= idea 2: several listeners identify an unknown signal =================
        // (a) Unknown UART baud. A reference UART talks at an unknown bit time; three MON
        // engines listen at three guesses (40, 60 and 90 cycles per bit) and the probe
        // measures the shortest gap between edges. Exactly one guess decodes every byte with
        // no error, and it is the guess nearest the probe's measurement.
        for (n = 0; n < 3; n = n + 1) begin
            L = (n == 0) ? 41 : (n == 1) ? 59 : 92;
            load("programs/uart.mem", UART_ROWS, UART_OD, UART_LSB, UART_EV_A, UART_EV_B, UART_EV_M, 16'd30);
            role[1] = 2'd2; role[2] = 2'd2; role[3] = 2'd2; ev[1] = UART_EV_M; ev[2] = UART_EV_M; ev[3] = UART_EV_M;
            p0e[1] = 40 - FL; p0e[2] = 60 - FL; p0e[3] = 90 - FL;
            write_image(256);
            run_mask = 4'b1110;
            probe_clr = 1; @(negedge clk); probe_clr = 0;
            run = 1;
            repeat (60) @(negedge clk);
            for (j = 0; j < 6; j = j + 1) ref_uart((j == 0) ? 8'h55 : $random(seed), L, 1);
            repeat (200) @(negedge clk);
            // the host's pick: the guess nearest the shortest measured gap
            gbest = 1;
            if ((probe_gap > 60 ? probe_gap - 60 : 60 - probe_gap) < (probe_gap > 40 ? probe_gap - 40 : 40 - probe_gap)) gbest = 2;
            if ((probe_gap > 90 ? probe_gap - 90 : 90 - probe_gap) < (probe_gap > 60 ? probe_gap - 60 : 60 - probe_gap) && gbest == 2) gbest = 3;
            gsel = 0;
            for (e = 1; e < 4; e = e + 1) begin
                ckeep[e] = (errc(e) == 0 && frames(e) == 6);
                if (ckeep[e]) gsel = (gsel == 0) ? e : -1;
            end
            $display("     baud %0d cycles/bit: probe gap %0d; guess 40: %0d frames %0d errs, 60: %0d/%0d, 90: %0d/%0d",
                     L, probe_gap, frames(1), errc(1), frames(2), errc(2), frames(3), errc(3));
            if (gsel != n + 1) fail("idea 2 baud: not exactly the right guess decoded cleanly");
            if (gbest != n + 1) fail("idea 2 baud: probe measurement points at the wrong guess");
            if (probe_gap < L - 2 || probe_gap > L + 2) fail("idea 2 baud: probe gap is not one bit time");
        end
        $display("ok  idea 2: unknown UART baud (41, 59, 92 cycles/bit) found by 3 listeners at 3 guesses + the edge probe");

        // (b) Unknown protocol. Engine 0 is the unknown device (UART, SPI mode 0 or I2C, as
        // controller); engines 1-3 all watch the same lines as UART, SPI and I2C listeners
        // from one image. Only the listener for the protocol actually on the wire counts every
        // frame with no error. (An independent I2C target in this file ACKs every byte.)
        for (n = 0; n < 3; n = n + 1) begin
            for (i = 0; i < 256; i = i + 1) img[i] = 0;
            $readmemh("programs/ident.mem", img, 0, IDENT_ROWS - 1);
            role[0] = 2'd0; role[1] = 2'd2; role[2] = 2'd2; role[3] = 2'd2;
            per_eng = 1; lshp = 0; bridge = 0; nrzi = 0; inv = 0;
            od = 4'b0011; wdt = 16'd4000;
            ent = {IDENT_I2C_BASE[7:0], IDENT_SPI_BASE[7:0], IDENT_UART_BASE[7:0],
                   (n == 0) ? IDENT_UART_BASE[7:0] : (n == 1) ? IDENT_SPI_BASE[7:0] : IDENT_I2C_BASE[7:0]};
            lse = {1'b0, 1'b0, 1'b1, (n == 0) ? 1'b1 : 1'b0};
            ev[0] = (n == 0) ? IDENT_UART_EV_A : (n == 1) ? IDENT_SPI_EV_A : IDENT_I2C_EV_A;
            ev[1] = IDENT_UART_EV_M; ev[2] = IDENT_SPI_EV_M; ev[3] = IDENT_I2C_EV_M;
            p0e[0] = (n == 0) ? 14 : 9; p0e[1] = 14; p0e[2] = 9; p0e[3] = 9;
            write_image(256);
            run_mask = 4'b1111; i2c_tgt = (n == 2);
            run = 1;
            repeat (60) @(negedge clk);
            for (j = 0; j < 6; j = j + 1) begin
                push(0, $random(seed));
                repeat ((n == 0) ? 11 * 16 + 40 : (n == 1) ? 260 : 10) @(negedge clk);
            end
            repeat (3000) @(negedge clk);
            gsel = 0;
            for (e = 1; e < 4; e = e + 1) begin
                ckeep[e] = (errc(e) == 0 && frames(e) == ((n == 2) ? 3 : 6));
                if (ckeep[e]) gsel = (gsel == 0) ? e : -1;
            end
            $display("     %0s on the wire: UART listener %0d frames %0d errs, SPI %0d/%0d, I2C %0d/%0d (device errs %0d)",
                     (n == 0) ? "UART" : (n == 1) ? "SPI" : "I2C",
                     frames(1), errc(1), frames(2), errc(2), frames(3), errc(3), errc(0));
            if (errc(0) != 0) fail("idea 2 protocol: the unknown device itself raised an error");
            if (gsel != n + 1) fail("idea 2 protocol: not exactly the right listener scored clean");
            run = 0; i2c_tgt = 0; ext_pull = 0;
        end
        $display("ok  idea 2: UART vs SPI vs I2C told apart by 3 listeners running different protocols at once");
        per_eng = 0; run_mask = 4'b0111; od = 0;

        // ---- readback: two role-A controllers on one open-drain line ----
        load("programs/arb.mem", ARB_ROWS, ARB_OD, ARB_LSB, ARB_EV_A, ARB_EV_B, ARB_EV_M, 16'd8);
        role[0] = 2'd0; role[1] = 2'd1; role[2] = 2'd0;
        push(0, 8'h5A); push(2, 8'h59);
        run = 1;
        repeat (400) @(negedge clk);
        if (!halted[0] || !halted[2] || frames(0) != 0 || frames(2) != 1) begin
            $display("FAIL arb: halted %b, frames %0d/%0d (expected loser 0, winner 1)", halted, frames(0), frames(2));
            $fatal(1);
        end
        exp_q[0] = 8'h59; expect_rx(1, "arb B", 1);
        if (|err_count) fail("arb: unexpected errors");
        $display("ok  arb: the 0x5a controller read back a 0, let go and halted; B got 59");

        // ---- readback: clock stretching (SCL is lane 0) ----
        load("programs/i2c_stretch.mem", I2C_STRETCH_ROWS, I2C_STRETCH_OD, I2C_STRETCH_LSB,
             I2C_STRETCH_EV_A, I2C_STRETCH_EV_B, I2C_STRETCH_EV_M, 16'd8);
        run = 1;
        repeat (100) @(negedge clk);
        ext_pull = 1;
        repeat (40) @(negedge clk);
        nb = frames(0);
        repeat (400) @(negedge clk);
        if (frames(0) != nb) fail("stretch: a clock completed while SCL was held low");
        ext_pull = 0;
        repeat (400) @(negedge clk);
        if (frames(0) < nb + 10) fail("stretch: clock did not resume");
        $display("ok  stretch: no clock while SCL held low, %0d clocks after release", frames(0) - nb);

        // ---- PS/2: a protocol the ISA was never designed for; odd parity on chip (parodd) ----
        // ps2_rx: device -> host. Engine 0 = device (makes CLK), engine 1 = host, engine 2 = MON.
        for (n = 0; n < 6; n = n + 1) begin
            P = (n < 3) ? 16'd20 : (n == 5) ? 16'd900 : 16'd20 + ({$random(seed)} % 40);   // n=5: real PS/2 speed, 16.6 kHz
            load("programs/ps2_rx.mem", PS2_RX_ROWS, PS2_RX_OD, PS2_RX_LSB, PS2_RX_EV_A, PS2_RX_EV_B, PS2_RX_EV_M, P);
            exp_q[0] = (n == 0) ? 8'h1C : (n == 1) ? 8'hF0 : (n == 2) ? 8'hFA : $random(seed);  // 'A' make, break, ACK
            exp_q[1] = $random(seed);
            push(0, exp_q[0]); push(0, exp_q[1]);
            run = 1;
            repeat (2 * 34 * (P + FL) + 300) @(negedge clk);
            expect_clean("ps2 rx", 8'd2);
            expect_rx(1, "ps2 rx host", 2); expect_rx(2, "ps2 rx MON", 2);
        end
        // The reference device (testbench) -> engine host, incl. a parity error and a bad stop bit.
        load("programs/ps2_rx.mem", PS2_RX_ROWS, PS2_RX_OD, PS2_RX_LSB, PS2_RX_EV_A, PS2_RX_EV_B, PS2_RX_EV_M, 16'd20);
        role[0] = 2'd2;                                       // engine 0 also just listens
        run = 1; repeat (40) @(negedge clk);
        for (n = 0; n < 8; n = n + 1) begin
            exp_q[n] = (n == 0) ? 8'h00 : (n == 1) ? 8'hFF : $random(seed);
            ref_ps2_send(exp_q[n], oddpar(exp_q[n]), 1'b1, 50 + n * 7);
        end
        expect_clean("ps2 ref dev", 8'd8);
        expect_rx(1, "ps2 ref dev host", 8); expect_rx(2, "ps2 ref dev MON", 8); expect_rx(0, "ps2 ref dev MON0", 8);
        ref_ps2_send(8'h5A, ~oddpar(8'h5A), 1'b1, 50);       // wrong parity: caught on chip
        // the parity error, then the frame's leftover stop clock read as a false start: 2 errors
        if (errc(1) != 2 || errc(2) != 2 || errc(0) != 2) fail("ps2 ref dev: bad parity should give 2 errors on host and both MONs");
        if (err_pc[15:8] != 8'd9 || err_pc[23:16] != 8'd9 || err_code[3:2] != 2'd1)
            fail("ps2 ref dev: first error is not a mismatch at the parity check row");
        drain(0); drain(1); drain(2);
        ref_ps2_send(8'hC3, oddpar(8'hC3), 1'b1, 50);        // the next good frame after the error is clean
        exp_q[0] = 8'hC3; expect_rx(1, "ps2 after parity error", 1); drain(0); drain(2);
        if (errc(1) != 2) fail("ps2 ref dev: good frame after a parity error should be clean");
        ref_ps2_send(8'h33, oddpar(8'h33), 1'b0, 50);        // stop bit low: framing error on chip
        if (errc(1) != 3 || errc(2) != 3) fail("ps2 ref dev: stop bit low should give one more error on host and MON");
        $display("ok  ps2 rx: engine device <-> engine host + MON (3 fixed, 2 random periods, 1 at real 16.6 kHz), reference device 8 bytes at 8 clock rates, bad parity and bad stop bit caught on chip");

        // ps2_tx: host -> device. Engine 0 = host, engine 1 = device (makes CLK, ACKs), engine 2 = MON.
        for (n = 0; n < 6; n = n + 1) begin
            P = (n < 3) ? 16'd20 : (n == 5) ? 16'd900 : 16'd20 + ({$random(seed)} % 40);   // n=5: real PS/2 speed, 16.6 kHz
            load("programs/ps2_tx.mem", PS2_TX_ROWS, PS2_TX_OD, PS2_TX_LSB, PS2_TX_EV_A, PS2_TX_EV_B, PS2_TX_EV_M, P);
            exp_q[0] = (n == 0) ? 8'hFF : (n == 1) ? 8'hED : (n == 2) ? 8'hF4 : $random(seed);  // reset, LEDs, enable
            exp_q[1] = $random(seed);
            push(0, exp_q[0]); push(0, exp_q[1]);
            run = 1;
            repeat (2 * 90 * (P + FL) + 400) @(negedge clk);
            expect_clean("ps2 tx", 8'd2);
            expect_rx(1, "ps2 tx device", 2); expect_rx(2, "ps2 tx MON", 2);
        end
        // Engine host -> the reference device (testbench), which checks start, parity, stop.
        load("programs/ps2_tx.mem", PS2_TX_ROWS, PS2_TX_OD, PS2_TX_LSB, PS2_TX_EV_A, PS2_TX_EV_B, PS2_TX_EV_M, 16'd20);
        role[1] = 2'd2;                                       // engine 1 only listens; the testbench is the device
        run = 1;
        for (n = 0; n < 6; n = n + 1) begin : ps2ref
            reg [7:0] rb; reg rp, rok;
            exp_q[n] = (n == 0) ? 8'h00 : (n == 1) ? 8'hFF : $random(seed);
            push(0, exp_q[n]);
            ref_ps2_recv(40 + n * 9, rb, rp, rok);
            if (!rok || rb !== exp_q[n] || rp !== oddpar(exp_q[n])) begin
                $display("FAIL ps2 ref recv: ok=%b got %02h p=%b, expected %02h p=%b", rok, rb, rp, exp_q[n], oddpar(exp_q[n]));
                $fatal(1);
            end
        end
        repeat (100) @(negedge clk);
        expect_clean("ps2 ref recv", 8'd6);
        $display("ok  ps2 tx: engine host <-> engine device + MON (3 fixed, 2 random periods, 1 at real 16.6 kHz), engine host -> reference device 6 bytes at 6 clock rates, start/parity/stop/ACK checked");

        // ---- UART 8E1: the same parity rows give even parity (pareven) ----
        for (n = 0; n < 4; n = n + 1) begin
            P = (n == 0) ? 16'd40 - FL : 16'd12 + ({$random(seed)} % 40);
            load("programs/uart_8e1.mem", UART_8E1_ROWS, UART_8E1_OD, UART_8E1_LSB, UART_8E1_EV_A, UART_8E1_EV_B, UART_8E1_EV_M, P);
            for (j = 0; j < 3; j = j + 1) begin exp_q[j] = (n == 0 && j == 0) ? 8'h00 : (n == 0 && j == 1) ? 8'hFF : $random(seed); push(0, exp_q[j]); end
            run = 1;
            repeat (3 * 12 * (P + FL) + 200) @(negedge clk);
            expect_clean("uart 8e1", 8'd3);
            expect_rx(1, "uart 8e1 B", 3); expect_rx(2, "uart 8e1 MON", 3);
        end
        load("programs/uart_8e1.mem", UART_8E1_ROWS, UART_8E1_OD, UART_8E1_LSB, UART_8E1_EV_A, UART_8E1_EV_B, UART_8E1_EV_M, 16'd40 - FL);
        role[0] = 2'd2; run = 1; repeat (20) @(negedge clk);
        ref_uart_p(8'h96, 40, ^8'h96);                        // good even parity from an outside device
        ref_uart_p(8'h97, 40, ~^8'h97);                       // bad parity
        if (errc(1) != 1 || errc(2) != 1) fail("uart 8e1: one bad-parity frame should give exactly one error on B and MON");
        exp_q[0] = 8'h96; expect_rx(1, "uart 8e1 ref B", 1);
        $display("ok  uart 8e1: engine A -> B + MON at 4 periods, outside device good frame decoded, bad parity caught on chip");

        // ---- I2C register read (write-then-read, repeated START, controller ACK/NACK) at 400 kHz and 100 kHz ----
        for (n = 0; n < 4; n = n + 1) begin
            load("programs/i2c_read.mem", I2C_READ_ROWS, I2C_READ_OD, I2C_READ_LSB, I2C_READ_EV_A, I2C_READ_EV_B, I2C_READ_EV_M, 16'd50 - FL);
            if (n == 1) begin p0e[0] = 180 - FL; p0e[1] = 180 - FL; p0e[2] = 180 - FL; p1e[0] = 240 - FL; p1e[1] = 240 - FL; p1e[2] = 240 - FL; end
            scl_reset();
            if (n >= 2) begin P = 20 + ({$random(seed)} % 60); for (j = 0; j < 3; j = j + 1) begin p0e[j] = P; p1e[j] = P + ({$random(seed)} % 40); end end
            exp_q[0] = 8'hA0; exp_q[1] = (n == 0) ? 8'h10 : $random(seed); exp_q[2] = 8'hA1;
            exp_q[3] = (n == 0) ? 8'h5A : $random(seed); exp_q[4] = (n == 0) ? 8'h00 : $random(seed);
            push(0, exp_q[0]); push(0, exp_q[1]); push(0, exp_q[2]); push(1, exp_q[3]); push(1, exp_q[4]);
            run = 1;
            repeat (60 * (2 * (p0e[0] + FL) + p1e[0] + FL) + 500) @(negedge clk);
            expect_clean("i2c read", 8'd1);
            if (n < 2) begin
                $display("     %0s: shortest SCL period %0d cycles, low %0d, high %0d", (n == 0) ? "400 kHz" : "100 kHz", scl_per, scl_lo, scl_hi);
                if (n == 0 && (scl_per < 150 || scl_lo < 78 || scl_hi < 36)) fail("i2c read: 400 kHz timing out of spec");
                if (n == 1 && (scl_per < 600 || scl_lo < 282 || scl_hi < 240)) fail("i2c read: 100 kHz timing out of spec");
            end
            expect_rx(2, "i2c read MON", 5);
            for (j = 0; j < 2; j = j + 1) exp_q[j] = exp_q[3 + j];
            expect_rx(0, "i2c read controller", 2);
            exp_q[0] = 8'hA0; exp_q[2] = 8'hA1;            // exp_q[1] (register) was overwritten above
        end
        $display("ok  i2c read: engine controller <-> engine target + MON at 400 kHz, 100 kHz and 2 random timings (repeated START, ACK then NACK)");

        // engine controller -> reference register device (testbench), 400 and 100 kHz
        for (j = 0; j < 256; j = j + 1) rt_mem[j] = j * 7 + 3;
        for (n = 0; n < 2; n = n + 1) begin : rtread
            reg [7:0] rg;
            load("programs/i2c_read.mem", I2C_READ_ROWS, I2C_READ_OD, I2C_READ_LSB, I2C_READ_EV_A, I2C_READ_EV_B, I2C_READ_EV_M, 16'd50 - FL);
            role[1] = 2'd2;                                             // engine 1 only listens
            if (n == 1) begin for (j = 0; j < 3; j = j + 1) begin p0e[j] = 180 - FL; p1e[j] = 240 - FL; end end
            rt_reset(0); rt_addr = 7'h50;
            rg = 8'h3C + n * 40;
            push(0, 8'hA0); push(0, rg); push(0, 8'hA1);
            run = 1;
            repeat (60 * (2 * (p0e[0] + FL) + p1e[0] + FL) + 500) @(negedge clk);
            expect_clean("i2c ref target", 8'd1);
            exp_q[0] = rg * 7 + 3; exp_q[1] = (rg + 1) * 7 + 3; expect_rx(0, "i2c ref target read", 2);
            if (rt_starts != 2 || rt_stops != 1 || rt_acks != 1 || rt_nacks != 1)
                fail("i2c ref target: expected START + repeated START, 1 ACK, 1 NACK, 1 STOP");
            rt_en = 0;
        end
        // wrong address: the device stays silent, the controller sees the missing ACK
        load("programs/i2c_read.mem", I2C_READ_ROWS, I2C_READ_OD, I2C_READ_LSB, I2C_READ_EV_A, I2C_READ_EV_B, I2C_READ_EV_M, 16'd50 - FL);
        role[1] = 2'd2; rt_reset(0); rt_addr = 7'h51;
        push(0, 8'hA0); push(0, 8'h00); push(0, 8'hA1);
        run = 1; repeat (3000) @(negedge clk);
        if (errc(0) < 1 || err_pc[7:0] != 8'd9) fail("i2c read: no ACK from a missing device should fail at the address ACK check");
        rt_en = 0;
        $display("ok  i2c read: engine controller -> reference register device at 400 and 100 kHz; missing device caught at the ACK");

        // reference controller (testbench) reads from the engine target
        for (n = 0; n < 2; n = n + 1) begin : rcread
            reg [7:0] d0, d1; reg [2:0] ks;
            load("programs/i2c_read.mem", I2C_READ_ROWS, I2C_READ_OD, I2C_READ_LSB, I2C_READ_EV_A, I2C_READ_EV_B, I2C_READ_EV_M, 16'd50 - FL);
            role[0] = 2'd2;                                             // engine 0 only listens; the testbench is the controller
            exp_q[3] = $random(seed); exp_q[4] = $random(seed);
            push(1, exp_q[3]); push(1, exp_q[4]);
            run = 1; repeat (20) @(negedge clk);
            rc_reg_read(7'h50, 8'h22, (n == 0) ? 75 : 300, d0, d1, ks);
            repeat (50) @(negedge clk);
            if (ks !== 3'b111 || d0 !== exp_q[3] || d1 !== exp_q[4]) begin
                $display("FAIL i2c rc read: acks %b data %02h %02h, expected 111 %02h %02h", ks, d0, d1, exp_q[3], exp_q[4]); $fatal(1);
            end
            expect_clean("i2c rc read", 8'd1);
            exp_q[0] = 8'hA0; exp_q[1] = 8'h22; exp_q[2] = 8'hA1; expect_rx(1, "i2c rc read target", 3);
            exp_q[3] = d0; exp_q[4] = d1; expect_rx(2, "i2c rc read MON", 5);
        end
        $display("ok  i2c read: reference controller reads 2 bytes from the engine target at 400 and 100 kHz; target checked ACK, NACK and STOP");

        // clock stretching: i2c_read_cs against a device that holds SCL low after every fall
        for (n = 0; n < 6; n = n + 1) begin : cs
            integer t0, t1;
            load("programs/i2c_read_cs.mem", I2C_READ_CS_ROWS, I2C_READ_CS_OD, I2C_READ_CS_LSB, I2C_READ_CS_EV_A,
                 I2C_READ_CS_EV_B, I2C_READ_CS_EV_M, 16'd50 - FL);
            role[1] = 2'd2;
            rt_reset((n == 0) ? 0 : (n == 1) ? 120 : (n == 2) ? 300 + ({$random(seed)} % 300) : (n == 5) ? 300 : {$random(seed)} % 600);
            rt_addr = 7'h50;
            if (n == 5) begin for (j = 0; j < 3; j = j + 1) begin p0e[j] = 180 - FL; p1e[j] = 240 - FL; end end   // 100 kHz
            push(0, 8'hA0); push(0, 8'h05); push(0, 8'hA1);
            t0 = $time;
            run = 1;
            while (frames(0) == 0 && ($time - t0) < 3000000) @(negedge clk);
            t1 = $time;
            repeat (50) @(negedge clk);
            expect_clean("i2c stretch", 8'd1);
            exp_q[0] = 8'h05 * 7 + 3; exp_q[1] = 8'h06 * 7 + 3; expect_rx(0, "i2c stretch read", 2);
            if (n > 0 && rt_stretched < 40) fail("i2c stretch: the device should have stretched every clock");
            $display("     stretch %0d cycles per clock: %0d stretches, transaction %0d cycles", rt_stretch, rt_stretched, (t1 - t0) / 10);
            rt_en = 0;
        end
        // control: the program without the wait can't follow a stretching device
        load("programs/i2c_read.mem", I2C_READ_ROWS, I2C_READ_OD, I2C_READ_LSB, I2C_READ_EV_A, I2C_READ_EV_B, I2C_READ_EV_M, 16'd50 - FL);
        role[1] = 2'd2; rt_reset(400); rt_addr = 7'h50;
        push(0, 8'hA0); push(0, 8'h05); push(0, 8'hA1);
        run = 1; repeat (40000) @(negedge clk);
        if (errc(0) == 0 && errc(2) == 0 && !rx_empty[0] && rx_data[7:0] == 8'h05 * 7 + 3)
            fail("i2c stretch control: plain i2c_read should not survive a stretching device");
        rt_en = 0; ext_pull = 0;
        $display("ok  i2c stretch: controller waits for SCL (no stretch, 120, 3 random up to 600 cycles per clock at 400 kHz, 300 at 100 kHz) and reads the right bytes; plain program fails on a 400-cycle stretch");

        // ---- I2C: an engine TARGET stretches the clock until the host gives it data (readback) ----
        // i2c_read_ts: before each data byte the target holds SCL low itself and loads the byte;
        // with an empty TX FIFO the load stalls and SCL stays low. The controller reads back its
        // released SCL (rb) and waits. n=0: data ready (no stretch); n=1,2: data pushed late at
        // 400 and 100 kHz; n=3: random timing and delays.
        for (n = 0; n < 4; n = n + 1) begin : ts
            integer c, d1, d2, bitc, lo_run, lo_max;
            load("programs/i2c_read_ts.mem", I2C_READ_TS_ROWS, I2C_READ_TS_OD, I2C_READ_TS_LSB, I2C_READ_TS_EV_A,
                 I2C_READ_TS_EV_B, I2C_READ_TS_EV_M, 16'd50 - FL);
            if (n == 2) begin for (j = 0; j < 3; j = j + 1) begin p0e[j] = 180 - FL; p1e[j] = 240 - FL; end end
            if (n == 3) begin P = 20 + ({$random(seed)} % 60); for (j = 0; j < 3; j = j + 1) begin p0e[j] = P; p1e[j] = P + ({$random(seed)} % 40); end end
            bitc = 2 * (p0e[0] + FL) + p1e[0] + FL + 20;
            d1 = 28 * bitc + ((n == 3) ? 500 + {$random(seed)} % 6000 : 3000);
            d2 = 9 * bitc + ((n == 3) ? 500 + {$random(seed)} % 6000 : 2000);
            exp_q[0] = 8'hA0; exp_q[1] = $random(seed); exp_q[2] = 8'hA1; exp_q[3] = $random(seed); exp_q[4] = $random(seed);
            push(0, exp_q[0]); push(0, exp_q[1]); push(0, exp_q[2]);
            if (n == 0) begin push(1, exp_q[3]); push(1, exp_q[4]); end
            run = 1; c = 0; lo_run = 0; lo_max = 0;
            while (frames(0) == 0 && c < 200000) begin
                tx_wr = 0;
                if (n > 0 && c == d1)      begin tx_wr[1] = 1; tx_data = exp_q[3]; end
                if (n > 0 && c == d1 + d2) begin tx_wr[1] = 1; tx_data = exp_q[4]; end
                @(negedge clk); c = c + 1;
                if (!bus[0]) begin lo_run = lo_run + 1; if (lo_run > lo_max) lo_max = lo_run; end else lo_run = 0;
            end
            tx_wr = 0;
            repeat (50) @(negedge clk);
            expect_clean("i2c target stretch", 8'd1);
            expect_rx(2, "i2c target stretch MON", 5);
            exp_q[0] = 8'hA0; exp_q[2] = 8'hA1; expect_rx(1, "i2c target stretch tgt", 3);
            exp_q[0] = exp_q[3]; exp_q[1] = exp_q[4]; expect_rx(0, "i2c target stretch ctl", 2);
            if (n == 0 && lo_max > 2 * (p0e[0] + FL) + 40) fail("i2c target stretch: SCL held low with data ready");
            if (n > 0 && lo_max < 1000) fail("i2c target stretch: target did not hold SCL low while it had no data");
            $display("     %0s: longest SCL low %0d cycles, transaction %0d cycles",
                     (n == 0) ? "data ready  " : (n == 1) ? "late, 400k " : (n == 2) ? "late, 100k " : "late, random", lo_max, c);
        end
        // control: plain i2c_read, where the target loads in a row the controller owns, can't stretch
        load("programs/i2c_read.mem", I2C_READ_ROWS, I2C_READ_OD, I2C_READ_LSB, I2C_READ_EV_A, I2C_READ_EV_B, I2C_READ_EV_M, 16'd50 - FL);
        push(0, 8'hA0); push(0, 8'h33); push(0, 8'hA1);
        run = 1; repeat (28 * 200 + 3000) @(negedge clk);
        push(1, 8'h5C); push(1, 8'hC5);
        repeat (20000) @(negedge clk);
        if (errc(0) == 0 && errc(2) == 0 && !rx_empty[0] && rx_data[7:0] == 8'h5C)
            fail("i2c target stretch control: plain i2c_read should not survive a late target");
        $display("ok  i2c target stretch: engine target holds SCL low until the host pushes its byte (no stretch, late at 400k and 100k, random); controller waits via readback; plain program fails");

        // ---- lemma: exhaustive single-row combinations (4 lanes x 4 ops x 2 owners) ----
        lemma(16'd4, 1'b0, fails_a);
        lemma(16'd3, 1'b0, fails_b);
        if (fails_a != 0) begin $display("FAIL lemma: %0d of 4096 rows failed at P=4", fails_a); $fatal(1); end
        if (fails_b == 0) fail("lemma: P=3 should fail (documented minimum P >= 4)");
        $display("ok  lemma: all 4096 single rows clean at P=4; %0d fail at P=3 (minimum period confirmed)", fails_b);
        lemma(16'd4, 1'b1, fails_a);
        if (fails_a != 0) begin $display("FAIL readback lemma: %0d rows failed at P=4", fails_a); $fatal(1); end
        $display("ok  readback lemma: all 4096 rows clean at P=4 with rb set");

        if (run_cycles < 100000) fail("SRAM lockstep: too few running cycles compared");
        $display("sram lockstep: %0d cycles compared (%0d running), shared SRAM and flop builds identical every cycle",
                 lock_cycles, run_cycles);
        $display("SELFCHECK PASS");
        $finish;
    end

    initial begin
        #2000000000;
        $display("FAIL: timeout");
        $fatal(1);
    end
endmodule
`default_nettype wire
