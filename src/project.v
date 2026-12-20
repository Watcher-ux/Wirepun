/*
 * protoemu lab-b, hybrid test branch: 4 engines in two blocks of 2, each block sharing
 * its own program image (one SRAM per block, fixed turns of 2, FL = 3), edge tracking,
 * NRZI lanes, the engine-to-engine bridge with an edit rule (interposer) and an
 * edge-timing probe.
 * Copyright (c) 2026 Ansh Choubey
 * SPDX-License-Identifier: Apache-2.0
 *
 * Pins
 *   ui_in[0] SCK, ui_in[1] CS_n, ui_in[2] MOSI   host SPI target (mode 0, SCK <= clk/8)
 *   uo_out[0] MISO
 *   uo_out[1] engine 0 error latched, uo_out[2] engine 1 error latched
 *   uo_out[3] any engine halted
 *   uo_out[7:4] internal loopback bus (pin mode 3), for a scope or logic analyser
 *   uio[3:0] lanes of the even engines, uio[7:4] lanes of the odd engines (pin mode 0)
 *   ui_in[7:4] sniff-only lanes (pin mode 2)
 * Host commands (byte 0 = command, byte 1 = address, then data):
 *   0x01 write program rows from row <addr>, 5 bytes per row, little-endian (row bits
 *        40-47 written as 0).
 *   0x06 the same with 6 bytes per row (all 48 bits: bit 40 = readback, 41-45 USB crc,
 *        crcout, crcclr, crcchk, sta; 46-47 spare).
 *        Two images: one IHP 256x48 SRAM for engines 0-1 and one for engines 2-3. Register
 *        0x7F bits 1:0 pick which memories a row write goes to (reset 3 = both, so an
 *        older host loads the same image everywhere). Rows are written only while every
 *        engine is stopped; a row write while any engine runs is ignored.
 *   0x02 write registers from <addr>     0x03 read registers from <addr>
 *   0x04 push bytes to engine <addr> TX FIFO (engine 0-3 in address bits 1:0)
 *   0x05 pop bytes from engine <addr> RX FIFO
 * Registers (engine e at 0x20*e): 0 role, 1-2 P0, 3-4 P1, 5-6 P2, 7 {polarity mask[3:0], open-drain mask[3:0]},
 *   8 lsb_first, 9 errvec, 10 entry, 11-12 watchdog, 13 bit0 run,
 *   14 {lane offset[3:2], pin mode[1:0]} (lane offset k: the engine's lane i uses pad lane
 *   (i + k) mod 4 of its pad group, both directions),
 *   15 NRZI lane mask[3:0] (N16: D ops on these push-pull lanes are NRZI-coded both ways).
 *      bit 4: USB bit stuffing on NRZI lanes; bit 5: CRC16 (else CRC5) for row bits 41-44.
 *   Engines sharing a pad combine as a wired-AND: low wins, never a short.
 * Global registers: 0x77 probe pad (0-7 uio, 8-15 ui_in; a write also clears the probe),
 *   0x78, 0x79, 0x7A edit rule match byte, compare mask, replacement byte,
 *   0x7C bridge mask (bit e: engine e's received bytes go straight into engine e+1's TX
 *   FIFO, mod 4) + bit 7 edit rule on (a bridged byte d with (d & mask) == (match & mask)
 *   goes out as the replacement byte); a write also clears the edit count,
 *   0x7E (write) run mask: bit e = run engine e (starts several engines on the same cycle).
 * Hybrid test branch (Dec 20): 4 engines in two blocks of 2, one SRAM per block, 2-way
 *   fixed turns (row fetch FL = 3 instead of 5). Same register map as main, plus 0x7F
 *   row-write memory mask (default both: the host loads one image into both SRAMs),
 *   0xFE engine count (4), 0xFD row fetch cycles (3). The bridge (0x7C) is the same ring
 *   as main, engine e -> (e + 1) mod 4: 0 -> 1 and 2 -> 3 inside a block (the cluster's
 *   own bridge), 1 -> 2 and 3 -> 0 across the two blocks (here in the top level, same
 *   rules and edit rule). Built from the 8-engine branch's two-block glue.
 * Status (read only, 0x80 + 0x20*e): 0 pc, 1 err_count, 2 valid_count,
 *   3 {err_latched, err_code[1:0], err_lane[2:0], halted, rx_empty}, 4 err_pc,
 *   5-6 err_tick, 7 {tx_full, run}, 8 RX FIFO level, 9 TX FIFO level (bytes).  0xF8 probe edge count, 0xF9-0xFA probe shortest gap
 *   between edges in cycles (0xFFFF = fewer than 2 edges), 0xFB edit count, 0xFC FIFO depth (16 bytes, TX and RX per engine). 0xFF reads the
 *   ID byte 0xB2.
 */

`default_nettype none

module tt_um_watcher_protoemu_b (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);
    localparam NENG = 4;              // hybrid test branch: two blocks of NB
    localparam NB   = 2;              // engines per block (one SRAM each, fixed turns, FL = NB + 1 = 3)
    localparam DEPTH = 256, AW = 8;   // one shared IHP 256x48 SRAM (plan B5/D1)
    localparam FIFO_AW = 4;           // TX and RX FIFO depth per engine = 2**FIFO_AW bytes (16), flip-flops;
                                      // everything else (levels, status, register 0xFC) follows it

    // ---------------- host SPI ----------------
    wire [7:0] cmd, addr, ptr, wr_ptr, wr_data;
    wire wr_stb, rd_stb, frame_start;
    reg  [7:0] rd_data;
    wire miso;
    protoemu_spi spi (.clk(clk), .rst_n(rst_n), .sck_pin(ui_in[0]), .csn_pin(ui_in[1]),
        .mosi_pin(ui_in[2]), .miso(miso), .cmd(cmd), .addr(addr), .ptr(ptr), .wr_ptr(wr_ptr),
        .wr_stb(wr_stb), .wr_data(wr_data), .rd_stb(rd_stb), .frame_start(frame_start),
        .rd_data(rd_data));

    // ---------------- config registers ----------------
    reg [7:0] cfg [0:NENG*16-1];     // engine e register i at e*16+i
    reg       bank;                  // 0x7B: engine registers reach engine 4*bank + k
    wire [2:0] wsel = {bank, wr_ptr[6:5]};
    integer e, i;
    integer ce, ci;    // loop variables used only in the clocked config block
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            for (ce = 0; ce < NENG; ce = ce + 1)
                for (ci = 0; ci < 16; ci = ci + 1)
                    cfg[ce*16+ci] <= 8'd0;
        end else if (wr_stb && cmd == 8'h02 && wr_ptr == 8'h7E) begin
            for (ce = 0; ce < NENG; ce = ce + 1)      // run mask: start engines together
                cfg[ce*16+13] <= {7'd0, wr_data[ce]};
        end else if (wr_stb && cmd == 8'h02 && !wr_ptr[7] && wr_ptr[4] == 1'b0)
            cfg[{wsel, wr_ptr[3:0]}] <= wr_data;
    end

    // ---------------- bridge mask, edit rule (idea 3), probe pad (idea 2) ----------------
    reg [NENG-1:0] bridge;
    reg            edit_en;
    reg [7:0]      edit_m, edit_k, edit_r;
    reg [3:0]      probe_pad;
    reg [1:0]      msel;             // 0x7F: row writes go to memory 0 (bit 0) and/or 1 (bit 1)
    wire g_wr = wr_stb && cmd == 8'h02;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            bridge <= 0; edit_en <= 1'b0; edit_m <= 8'd0; edit_k <= 8'd0; edit_r <= 8'd0; probe_pad <= 4'd0;
            bank <= 1'b0; msel <= 2'b11;
        end else if (g_wr) begin
            if (wr_ptr == 8'h7C) begin bridge[3:0] <= wr_data[3:0]; edit_en <= wr_data[7]; end
            if (wr_ptr == 8'h7F) msel <= wr_data[1:0];
            if (wr_ptr == 8'h78) edit_m <= wr_data;
            if (wr_ptr == 8'h79) edit_k <= wr_data;
            if (wr_ptr == 8'h7A) edit_r <= wr_data;
            if (wr_ptr == 8'h77) probe_pad <= wr_data[3:0];
        end
    wire edit_clr  = g_wr && (wr_ptr == 8'h7C || wr_ptr == 8'h7D);
    wire probe_clr = g_wr && wr_ptr == 8'h77;

    // ---------------- program rows ----------------
    reg [2:0]  bc;
    reg [7:0]  rp;
    reg [39:0] stage;
    reg        mem_we;
    reg [7:0]  mem_waddr;
    reg [47:0] mem_wdata;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            bc <= 0; rp <= 0; stage <= 0; mem_we <= 0; mem_waddr <= 0; mem_wdata <= 0;
        end else begin
            mem_we <= 0;
            if (frame_start) begin bc <= 0; rp <= addr; end
            else if (wr_stb && (cmd == 8'h01 || cmd == 8'h06)) begin
                // 0x01: 5 bytes per row (bits 40-47 = 0); 0x06: 6 bytes per row
                if (bc == ((cmd == 8'h06) ? 3'd5 : 3'd4)) begin
                    mem_we <= 1; mem_waddr <= rp;
                    mem_wdata <= (cmd == 8'h06) ? {wr_data, stage} : {8'd0, wr_data, stage[31:0]};
                    rp <= rp + 8'd1; bc <= 0;
                end else begin
                    stage[bc*8 +: 8] <= wr_data; bc <= bc + 3'd1;
                end
            end
        end
    end

    // ---------------- engines ----------------
    wire [NENG-1:0]    run, lsb_first;
    wire [NENG*2-1:0]  role;
    wire [NENG*16-1:0] p0, p1, p2, wdt;
    wire [NENG*4-1:0]  od, inv, nrzi;
    wire [NENG*2-1:0]  usbcfg;
    wire [NENG*8-1:0]  errvec, entry;
    wire [NENG*2-1:0]  pmode, lsh;
    genvar g;
    generate for (g = 0; g < NENG; g = g + 1) begin : cfgw
        assign role[g*2 +: 2]    = cfg[g*16+0][1:0];
        assign p0[g*16 +: 16]    = {cfg[g*16+2], cfg[g*16+1]};
        assign p1[g*16 +: 16]    = {cfg[g*16+4], cfg[g*16+3]};
        assign p2[g*16 +: 16]    = {cfg[g*16+6], cfg[g*16+5]};
        assign od[g*4 +: 4]      = cfg[g*16+7][3:0];
        assign inv[g*4 +: 4]     = cfg[g*16+7][7:4];   // N15 lane polarity
        assign lsb_first[g]      = cfg[g*16+8][0];
        assign errvec[g*8 +: 8]  = cfg[g*16+9];
        assign entry[g*8 +: 8]   = cfg[g*16+10];
        assign wdt[g*16 +: 16]   = {cfg[g*16+12], cfg[g*16+11]};
        assign run[g]            = cfg[g*16+13][0];
        assign pmode[g*2 +: 2]   = cfg[g*16+14][1:0];
        assign lsh[g*2 +: 2]     = cfg[g*16+14][3:2];  // lane offset
        assign nrzi[g*4 +: 4]    = cfg[g*16+15][3:0];  // N16 NRZI data lanes
        assign usbcfg[g*2 +: 2]  = cfg[g*16+15][5:4];  // USB helpers: [4] bit stuffing, [5] CRC16
    end endgenerate

    wire [NENG*4-1:0] lane_val, lane_oe;
    reg  [NENG*4-1:0] lane_in;
    wire [NENG-1:0]   tx_full, rx_empty, err_latched, halted;
    wire [NENG*8-1:0] rx_data, pc, err_count, valid_count, err_pc;
    wire [NENG*2-1:0] err_code;
    wire [NENG*16-1:0] err_tick;
    wire [NENG*3-1:0] err_lane;
    wire [NENG*(FIFO_AW+1)-1:0] tx_level, rx_level;
    wire [NENG-1:0] tx_wr = (wr_stb && cmd == 8'h04) ? (8'b0000_0001 << addr[2:0]) : 8'b0;
    wire [NENG-1:0] rx_rd = (rd_stb && cmd == 8'h05) ? (8'b0000_0001 << addr[2:0]) : 8'b0;

    // ---------------- two blocks: one IHP RM_IHPSG13_1P_256x48 + 2 engines each ----------------
    // Each block is the cluster with NENG = 2: its SRAM either writes a loader row (every
    // engine stopped, and its bit set in 0x7F) or reads the row of the engine whose turn it
    // is (fixed turns of 2, FL = 3). Instance names sram0, sram1 are used in src/config.json.
    //
    // Bridge ring e -> (e + 1) mod 4. Inside a block the cluster does 0 -> 1 and 2 -> 3; its
    // own 1 -> 0 and 3 -> 2 are masked off. 1 -> 2 and 3 -> 0 cross the blocks and are done
    // here through the blocks' host FIFO ports, with the cluster's rules: one byte per cycle
    // when the source has a byte and the sink has room; a host access to the source, or a
    // host write into the sink's block (it shares the block's write data), takes the cycle
    // and the bridge waits, so nothing is lost or doubled.
    wire [NENG-1:0] bmask = {1'b0, bridge[2], 1'b0, bridge[0]};
    wire xf1 = bridge[1] && !rx_empty[1] && !tx_full[2] && !(|tx_wr[3:2]) && !rx_rd[1];   // 1 -> 2
    wire xf3 = bridge[3] && !rx_empty[3] && !tx_full[0] && !(|tx_wr[1:0]) && !rx_rd[3];   // 3 -> 0
    wire [7:0] xs1 = rx_data[15:8], xs3 = rx_data[31:24];
    wire xh1 = edit_en && ((xs1 & edit_k) == (edit_m & edit_k));
    wire xh3 = edit_en && ((xs3 & edit_k) == (edit_m & edit_k));
    wire [7:0] xd1 = xh1 ? edit_r : xs1, xd3 = xh3 ? edit_r : xs3;
    wire [NENG-1:0] tx_wr_c = tx_wr | {1'b0, xf1, 1'b0, xf3};
    wire [NENG-1:0] rx_rd_c = rx_rd | {xf3, 1'b0, xf1, 1'b0};
    wire [15:0]     tx_dat_c = {xf1 ? xd1 : wr_data, xf3 ? xd3 : wr_data};    // block b: [b*8 +: 8]
    reg  [7:0]      xcnt;                     // cross-block edits (saturates at 255)
    wire [1:0]      xn = {1'b0, xf1 & xh1} + {1'b0, xf3 & xh3};
    always @(posedge clk or negedge rst_n)
        if (!rst_n) xcnt <= 8'd0;
        else if (edit_clr) xcnt <= 8'd0;
        else if (xn != 2'd0) xcnt <= (xcnt > 8'd255 - {6'd0, xn}) ? 8'd255 : xcnt + {6'd0, xn};
    reg men_q;                                // macros enabled out of reset (registered)
    always @(posedge clk) men_q <= rst_n;
    wire [15:0]  prog_addr;                   // block b: [b*8 +: 8]
    wire [95:0]  sram_dout;                   // block b: [b*48 +: 48]
    wire [1:0]   sw = {2{mem_we & ~|run}} & msel;   // row writes only while every engine is stopped
    wire [15:0]  ecnts;
    RM_IHPSG13_1P_256x48_c2_bm_bist sram0 (
        .A_CLK(clk), .A_MEN(men_q), .A_WEN(sw[0]), .A_REN(~sw[0]),
        .A_ADDR(sw[0] ? mem_waddr : prog_addr[7:0]), .A_DIN(mem_wdata), .A_DLY(1'b1),
        .A_DOUT(sram_dout[47:0]), .A_BM({48{1'b1}}),
        .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0),
        .A_BIST_REN(1'b0), .A_BIST_ADDR(8'd0), .A_BIST_DIN(48'd0), .A_BIST_BM(48'd0));
    RM_IHPSG13_1P_256x48_c2_bm_bist sram1 (
        .A_CLK(clk), .A_MEN(men_q), .A_WEN(sw[1]), .A_REN(~sw[1]),
        .A_ADDR(sw[1] ? mem_waddr : prog_addr[15:8]), .A_DIN(mem_wdata), .A_DLY(1'b1),
        .A_DOUT(sram_dout[95:48]), .A_BM({48{1'b1}}),
        .A_BIST_CLK(1'b0), .A_BIST_EN(1'b0), .A_BIST_MEN(1'b0), .A_BIST_WEN(1'b0),
        .A_BIST_REN(1'b0), .A_BIST_ADDR(8'd0), .A_BIST_DIN(48'd0), .A_BIST_BM(48'd0));
    genvar b;
    generate for (b = 0; b < 2; b = b + 1) begin : blk
        protoemu_cluster #(.NENG(NB), .DEPTH(DEPTH), .AW(AW), .FIFO_AW(FIFO_AW), .EXT_MEM(1)) cl (
            .clk(clk), .rst_n(rst_n), .mem_we(mem_we & msel[b]), .mem_waddr(mem_waddr), .mem_wdata(mem_wdata),
            .prog_addr(prog_addr[b*8 +: 8]), .prog_data(sram_dout[b*48 +: 48]),
            .bridge(bmask[b*NB +: NB]), .edit_en(edit_en), .edit_m(edit_m), .edit_k(edit_k), .edit_r(edit_r),
            .edit_clr(edit_clr), .edit_count(ecnts[b*8 +: 8]),
            .run(run[b*NB +: NB]), .role(role[b*NB*2 +: NB*2]), .p0(p0[b*NB*16 +: NB*16]), .p1(p1[b*NB*16 +: NB*16]),
            .p2(p2[b*NB*16 +: NB*16]), .wdt(wdt[b*NB*16 +: NB*16]), .od(od[b*NB*4 +: NB*4]), .inv(inv[b*NB*4 +: NB*4]),
            .nrzi(nrzi[b*NB*4 +: NB*4]), .usbcfg(usbcfg[b*NB*2 +: NB*2]),
            .lsb_first(lsb_first[b*NB +: NB]), .errvec(errvec[b*NB*8 +: NB*8]), .entry(entry[b*NB*8 +: NB*8]),
            .lane_in(lane_in[b*NB*4 +: NB*4]), .lane_val(lane_val[b*NB*4 +: NB*4]), .lane_oe(lane_oe[b*NB*4 +: NB*4]),
            .tx_wr(tx_wr_c[b*NB +: NB]), .tx_data(tx_dat_c[b*8 +: 8]), .tx_full(tx_full[b*NB +: NB]),
            .rx_rd(rx_rd_c[b*NB +: NB]), .rx_data(rx_data[b*NB*8 +: NB*8]), .rx_empty(rx_empty[b*NB +: NB]),
            .tx_level(tx_level[b*NB*(FIFO_AW+1) +: NB*(FIFO_AW+1)]), .rx_level(rx_level[b*NB*(FIFO_AW+1) +: NB*(FIFO_AW+1)]),
            .pc(pc[b*NB*8 +: NB*8]), .err_count(err_count[b*NB*8 +: NB*8]), .valid_count(valid_count[b*NB*8 +: NB*8]),
            .err_pc(err_pc[b*NB*8 +: NB*8]), .err_latched(err_latched[b*NB +: NB]), .halted(halted[b*NB +: NB]),
            .err_code(err_code[b*NB*2 +: NB*2]), .err_tick(err_tick[b*NB*16 +: NB*16]), .err_lane(err_lane[b*NB*3 +: NB*3]));
    end endgenerate
    wire [9:0] edit_sum = {2'd0, ecnts[7:0]} + {2'd0, ecnts[15:8]} + {2'd0, xcnt};
    wire [7:0] edit_count = |edit_sum[9:8] ? 8'hFF : edit_sum[7:0];   // both blocks + cross-block, saturating

    // ---------------- pins ----------------
    // pin mode: 0 own uio nibble (engines 0, 2: uio[3:0]; 1, 3: uio[7:4]), 1 engine 0's nibble (shared bus),
    //           2 sniff ui_in[7:4] (never drives), 3 internal loopback bus
    // lane offset: engine lane i <-> pad lane (i + k) mod 4 of its group, both ways
    function [3:0] rotl4(input [3:0] v, input [1:0] k);
        rotl4 = (k == 2'd0) ? v : (k == 2'd1) ? {v[2:0], v[3]} : (k == 2'd2) ? {v[1:0], v[3:2]} : {v[0], v[3:1]};
    endfunction
    function [3:0] rotr4(input [3:0] v, input [1:0] k);
        rotr4 = rotl4(v, 2'd0 - k);
    endfunction
    reg [NENG*4-1:0] pulls, oes;                              // per engine, already at pad positions
    always @* for (e = 0; e < NENG; e = e + 1) begin
        pulls[e*4 +: 4] = rotl4(lane_oe[e*4 +: 4] & ~lane_val[e*4 +: 4], lsh[e*2 +: 2]);
        oes[e*4 +: 4]   = rotl4(lane_oe[e*4 +: 4], lsh[e*2 +: 2]);
    end
    reg  [3:0] pull_n0, pull_n1, pull_lb;
    always @* begin
        pull_n0 = 4'h0; pull_n1 = 4'h0; pull_lb = 4'h0;
        for (e = 0; e < NENG; e = e + 1) begin
            case (pmode[e*2 +: 2])
                2'd0: if (e % 2 == 0) pull_n0 = pull_n0 | pulls[e*4 +: 4];
                      else        pull_n1 = pull_n1 | pulls[e*4 +: 4];
                2'd1: pull_n0 = pull_n0 | pulls[e*4 +: 4];
                2'd3: pull_lb = pull_lb | pulls[e*4 +: 4];
                default: ;
            endcase
        end
    end
    reg [3:0] oe_n0, oe_n1;
    always @* begin
        oe_n0 = 4'h0; oe_n1 = 4'h0;
        for (e = 0; e < NENG; e = e + 1) begin
            if (pmode[e*2 +: 2] == 2'd1 || (pmode[e*2 +: 2] == 2'd0 && e % 2 == 0))
                oe_n0 = oe_n0 | oes[e*4 +: 4];
            if (pmode[e*2 +: 2] == 2'd0 && e % 2 == 1)
                oe_n1 = oe_n1 | oes[e*4 +: 4];
        end
    end
    wire [3:0] lb_level = ~pull_lb;                            // pull-ups on the internal bus
    always @* begin
        for (e = 0; e < NENG; e = e + 1)
            case (pmode[e*2 +: 2])
                2'd0: lane_in[e*4 +: 4] = rotr4((e % 2 == 0) ? uio_in[3:0] : uio_in[7:4], lsh[e*2 +: 2]);
                2'd1: lane_in[e*4 +: 4] = rotr4(uio_in[3:0], lsh[e*2 +: 2]);
                2'd2: lane_in[e*4 +: 4] = rotr4(ui_in[7:4], lsh[e*2 +: 2]);
                default: lane_in[e*4 +: 4] = rotr4(lb_level, lsh[e*2 +: 2]);
            endcase
    end
    assign uio_out = {~pull_n1, ~pull_n0};
    assign uio_oe  = {oe_n1, oe_n0};
    assign uo_out  = {lb_level, |halted, err_latched[1], err_latched[0], miso};

    // ---------------- edge-timing probe (idea 2) ----------------
    wire [15:0] probe_lv = {ui_in, uio_in};
    wire [7:0]  probe_edges;
    wire [15:0] probe_gap;
    protoemu_probe probe (.clk(clk), .rst_n(rst_n), .clear(probe_clr), .line(probe_lv[probe_pad]),
        .edges(probe_edges), .min_gap(probe_gap));

    // ---------------- register reads ----------------
    wire       re = 1'b1;
    wire [2:0] ee = {bank, ptr[6:5]};
    always @* begin
        rd_data = 8'h00;
        if (cmd == 8'h05)
            rd_data = rx_data[addr[2:0]*8 +: 8];
        else if (ptr == 8'hFF)
            rd_data = 8'hB2;
        else if (ptr == 8'h77) rd_data = {4'd0, probe_pad};
        else if (ptr == 8'h78) rd_data = edit_m;
        else if (ptr == 8'h79) rd_data = edit_k;
        else if (ptr == 8'h7A) rd_data = edit_r;
        else if (ptr == 8'h7B) rd_data = {7'd0, bank};
        else if (ptr == 8'h7C) rd_data = {edit_en, 3'd0, bridge[3:0]};
        else if (ptr == 8'h7F) rd_data = {6'd0, msel};
        else if (ptr == 8'hFE) rd_data = NENG;            // engine count (a 4-engine chip reads 0)
        else if (ptr == 8'hFD) rd_data = NB + 1;          // row fetch cycles FL (a 4-engine chip reads 0)
        else if (ptr == 8'hF8) rd_data = probe_edges;
        else if (ptr == 8'hF9) rd_data = probe_gap[7:0];
        else if (ptr == 8'hFA) rd_data = probe_gap[15:8];
        else if (ptr == 8'hFB) rd_data = edit_count;
        else if (ptr == 8'hFC) rd_data = 1 << FIFO_AW;     // FIFO depth in bytes (an older chip reads 0)
        else if (!ptr[7] && re && !ptr[4])
            rd_data = cfg[{ee, ptr[3:0]}];
        else if (ptr[7] && re)
            case (ptr[3:0])
                4'd0: rd_data = pc[ee*8 +: 8];
                4'd1: rd_data = err_count[ee*8 +: 8];
                4'd2: rd_data = valid_count[ee*8 +: 8];
                4'd3: rd_data = {err_latched[ee], err_code[ee*2 +: 2], err_lane[ee*3 +: 3],
                                 halted[ee], rx_empty[ee]};
                4'd4: rd_data = err_pc[ee*8 +: 8];
                4'd5: rd_data = err_tick[ee*16 +: 8];
                4'd6: rd_data = err_tick[ee*16 + 8 +: 8];
                4'd7: rd_data = {6'd0, tx_full[ee], run[ee]};
                4'd8: rd_data = rx_level[ee*(FIFO_AW+1) +: FIFO_AW+1];   // bytes to pop
                4'd9: rd_data = tx_level[ee*(FIFO_AW+1) +: FIFO_AW+1];   // bytes not yet sent
                default: ;
            endcase
    end

    wire _unused = &{ena, ui_in[3], 1'b0};

`ifdef FORMAL
    // ---------------- formal properties (SymbiYosys, formal/top.sby) ----------------
    // Not built into the chip. Every input is free (any host traffic, any pin levels) and
    // the SRAM output is free (any program), so these hold for every program and config.
    reg f_init = 1'b1;
    always @(posedge clk) f_init <= 1'b0;
    always @* if (f_init) assume (!rst_n);
    reg [NENG-1:0] f_run_q = 0;               // run bits one cycle ago
    always @(posedge clk) f_run_q <= rst_n ? run : {NENG{1'b0}};
    integer fe, fk, fl;
    reg [3:0] f_pull0, f_pull1, f_drv0, f_drv1;
    always @* begin
        f_pull0 = 4'h0; f_pull1 = 4'h0; f_drv0 = 4'h0; f_drv1 = 4'h0;
        for (fe = 0; fe < NENG; fe = fe + 1) begin
            // engines whose lanes reach uio[3:0] (mode 1, or mode 0 for engines 0 and 2)
            // and uio[7:4] (mode 0 for engines 1 and 3); modes 2 and 3 reach no pad
            // with lane offset k, pad lane fk carries the engine's lane (fk - k) mod 4
            for (fk = 0; fk < 4; fk = fk + 1) begin
                fl = (fk - lsh[fe*2 +: 2]) & 3;
                if (pmode[fe*2 +: 2] == 2'd1 || (pmode[fe*2 +: 2] == 2'd0 && fe % 2 == 0)) begin
                    f_pull0[fk] = f_pull0[fk] | (lane_oe[fe*4 + fl] & ~lane_val[fe*4 + fl]);
                    f_drv0[fk]  = f_drv0[fk]  |  lane_oe[fe*4 + fl];
                end
                if (pmode[fe*2 +: 2] == 2'd0 && fe % 2 == 1) begin
                    f_pull1[fk] = f_pull1[fk] | (lane_oe[fe*4 + fl] & ~lane_val[fe*4 + fl]);
                    f_drv1[fk]  = f_drv1[fk]  |  lane_oe[fe*4 + fl];
                end
            end
        end
    end
    always @* if (rst_n) begin
        for (fk = 0; fk < 4; fk = fk + 1) begin
            // P3 one driver per pad: each uio pad has one output cell, driven only when an
            // engine mapped to it drives that lane; an engine in sniff or loopback mode
            // never moves a pad
            assert (uio_oe[fk]     == f_drv0[fk]);
            assert (uio_oe[fk + 4] == f_drv1[fk]);
            // ... and engines sharing a pad combine as a wired-AND: any engine pulling low
            // makes the pad low, and the pad is driven high only when none pulls low, so
            // two engines can never short each other
            if (f_pull0[fk]) assert (uio_oe[fk] && !uio_out[fk]);
            if (f_pull1[fk]) assert (uio_oe[fk + 4] && !uio_out[fk + 4]);
            if (uio_oe[fk] && uio_out[fk])         assert (!f_pull0[fk]);
            if (uio_oe[fk + 4] && uio_out[fk + 4]) assert (!f_pull1[fk]);
        end
        // P9 lane offset: an engine with offset k reads pad lane (i + k) mod 4 on its lane i
        // (the same rotation as P3 on the output side), in every pin mode
        for (fe = 0; fe < NENG; fe = fe + 1)
            for (fk = 0; fk < 4; fk = fk + 1) begin
                fl = (fk + lsh[fe*2 +: 2]) & 3;
                case (pmode[fe*2 +: 2])
                    2'd0: assert (lane_in[fe*4 + fk] == ((fe % 2 == 0) ? uio_in[fl] : uio_in[fl + 4]));
                    2'd1: assert (lane_in[fe*4 + fk] == uio_in[fl]);
                    2'd2: assert (lane_in[fe*4 + fk] == ui_in[fl + 4]);
                    default: assert (lane_in[fe*4 + fk] == lb_level[fl]);
                endcase
            end
        // P4 clean reset: out of reset, and whenever no engine was running last cycle,
        // every pad is released
        if (f_run_q == {NENG{1'b0}}) assert (uio_oe == 8'h00);
    end
    always @* if (!rst_n) assert (uio_oe == 8'h00);
    // registers come out of reset with every engine stopped
    always @(posedge clk) if (!f_init && $past(!rst_n) && rst_n) assert (run == {NENG{1'b0}});
`endif
endmodule
`default_nettype wire
