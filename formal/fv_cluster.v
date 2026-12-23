// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// Harness for the cluster (formal/cluster.sby): one block of 2 engines and its SRAM
// path (EXT_MEM = 1), every input free: any program rows, any config, any run pattern,
// any host FIFO traffic and lane levels.
`default_nettype none
module fv_cluster (input wire clk);
    localparam NENG = 2;                       // 2 engines per block, FL = 3
    (* anyseq *) wire rst_n;
    reg init = 1'b1;
    always @(posedge clk) init <= 1'b0;
    always @* if (init) assume (!rst_n);
    (* anyseq *) wire [NENG-1:0] run, lsb_first, tx_wr, rx_rd, bridge;
    (* anyseq *) wire [NENG*2-1:0] role;
    (* anyseq *) wire [NENG*16-1:0] p0, p1, p2, wdt;
    (* anyseq *) wire [NENG*4-1:0] od, inv, nrzi, lane_in;
    (* anyseq *) wire [NENG*2-1:0] usbcfg;
    (* anyseq *) wire [NENG*8-1:0] errvec, entry;
    (* anyseq *) wire [47:0] prog_data;
    (* anyseq *) wire [7:0] tx_data, edit_m, edit_k, edit_r;
    (* anyseq *) wire edit_en, edit_clr;
    wire [7:0] prog_addr, edit_count;
    wire [NENG*4-1:0] lane_val, lane_oe;
    wire [NENG-1:0] tx_full, rx_empty, err_latched, halted;
    wire [NENG*8-1:0] rx_data, pc, err_count, valid_count, err_pc;
    wire [NENG*2-1:0] err_code; wire [NENG*16-1:0] err_tick; wire [NENG*3-1:0] err_lane;
    protoemu_cluster #(.NENG(NENG), .DEPTH(256), .AW(8), .FIFO_AW(4), .EXT_MEM(1)) cl (
        .clk(clk), .rst_n(rst_n), .mem_we(1'b0), .mem_waddr(8'd0), .mem_wdata(48'd0),
        .prog_addr(prog_addr), .prog_data(prog_data), .run(run), .role(role),
        .p0(p0), .p1(p1), .p2(p2), .wdt(wdt), .od(od), .inv(inv), .nrzi(nrzi), .usbcfg(usbcfg),
        .lsb_first(lsb_first), .errvec(errvec), .entry(entry),
        .lane_in(lane_in), .lane_val(lane_val), .lane_oe(lane_oe),
        .bridge(bridge), .edit_en(edit_en), .edit_m(edit_m), .edit_k(edit_k), .edit_r(edit_r),
        .edit_clr(edit_clr), .edit_count(edit_count),
        .tx_wr(tx_wr), .tx_data(tx_data), .tx_full(tx_full), .rx_rd(rx_rd), .rx_data(rx_data),
        .rx_empty(rx_empty), .pc(pc), .err_count(err_count), .valid_count(valid_count),
        .err_pc(err_pc), .err_latched(err_latched), .halted(halted), .err_code(err_code),
        .err_tick(err_tick), .err_lane(err_lane));
endmodule
`default_nettype wire
