// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// The chip's 4-engine core with two program images, all engines on the same four pulled-up wires.
// fit/check.py writes the images, the settings (run.vh) and the host's actions (host.hex), and
// reads what this prints. Every 16-bit action is {what, engine, byte}: 1 push a byte, 2 wait for
// the 12-bit count in units of 16 clocks, 3 end.
`default_nettype none
`timescale 1ns/1ps
module tb_fit;
`include "run.vh"
    reg clk = 0, rst_n = 0; always #1 clk = ~clk;
    reg [47:0] m0 [0:255], m1 [0:255]; reg [15:0] host [0:`ACTIONS-1];
    initial begin $readmemh("img0.mem", m0); $readmemh("img1.mem", m1); $readmemh("host.hex", host); end
    wire [15:0] pa, lv, le; reg [95:0] pd = 0;
    always @(posedge clk) pd <= {m1[pa[15:8]], m0[pa[7:0]]};
    wire [3:0] low, bus; genvar g;
    generate for (g = 0; g < 4; g = g + 1) begin : pad
        assign low[g] = (le[g] & ~lv[g]) | (le[4+g] & ~lv[4+g]) | (le[8+g] & ~lv[8+g]) | (le[12+g] & ~lv[12+g]);
        assign bus[g] = ~low[g];
    end endgenerate
    reg [3:0] run = 0, tx_wr = 0, was = 0; reg [7:0] tx_data = 0;
    wire [31:0] rxd, vc, ec; wire [3:0] rxe, el, full;
    wire [3:0] rd = ~rxe & ~was & {4{rst_n}};
    always @(posedge clk) was <= rd;
    protoemu_hcore core(.clk(clk), .rst_n(rst_n), .mem_we(2'b0), .mem_waddr(8'd0), .mem_wdata(48'd0),
        .prog_addr(pa), .prog_data(pd), .run(run), .role(8'b01_00_01_00), .p0(`P0), .p1(`P1), .p2(`P2), .wdt(64'd0),
        .od(16'hFFFF), .inv(16'd0), .nrzi(16'd0), .usbcfg(8'd0), .lsb_first(`LSB), .errvec(`ERRVEC), .entry(`ENTRY),
        .lane_in({4{bus}}), .lane_val(lv), .lane_oe(le), .bridge(4'd0), .edit_en(1'b0), .edit_m(8'd0), .edit_k(8'd0),
        .edit_r(8'd0), .edit_clr(1'b0), .edit_count(), .tx_wr(tx_wr), .tx_data(tx_data), .tx_full(full), .rx_rd(rd),
        .rx_data(rxd), .rx_empty(rxe), .tx_level(), .rx_level(), .pc(), .err_count(ec), .valid_count(vc), .err_pc(),
        .err_latched(el), .halted(), .err_code(), .err_tick(), .err_lane());
    integer i, n, k = 0, rec = 0;
    always @(negedge clk) begin
        if (rst_n) for (i = 0; i < 4; i = i + 1) if (rd[i]) $display("rx %0d %0d", i, rxd[8*i +: 8]);
        if (rec != 0) $fwrite(rec, "%c", {4'd1, bus});             // one byte a clock, wires in bits 3:0
    end
    initial begin
        if ($test$plusargs("rec")) rec = $fopen("wires.bin", "wb");
        repeat (4) @(negedge clk); rst_n = 1; repeat (4) @(negedge clk); run = 4'hF; repeat (12) @(negedge clk);
        while (host[k][15:12] != 3) begin
            if (host[k][15:12] == 1) begin
                tx_wr = 4'd1 << host[k][9:8]; tx_data = host[k][7:0]; @(negedge clk); tx_wr = 0;
            end else begin
                n = 16 * host[k][11:0]; repeat (n) @(negedge clk);
                if (host[k][11:0] == `ROUND) $display("round errors %b frames %0d %0d %0d %0d", el, vc[7:0], vc[15:8], vc[23:16], vc[31:24]);
            end
            k = k + 1;
        end
        $finish;
    end
endmodule
