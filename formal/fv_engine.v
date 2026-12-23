// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// Formal harness for one engine (SymbiYosys, formal/engine.sby).
// Any program: mem_dout is a free value every cycle. Host registers are free
// constants (the register map writes them while the engine is stopped); run and
// the FIFO ports are free every cycle. FL = 3, as in the chip's 2-engine blocks.
`default_nettype none
module fv_engine (input wire clk);
    (* anyseq *)   wire        rst_n, run, tx_wr, rx_rd;
    (* anyseq *)   wire [7:0]  tx_data;
    (* anyseq *)   wire [3:0]  lane_in;
    (* anyseq *)   wire [47:0] mem_dout;
    (* anyconst *) wire [1:0]  role;
    (* anyconst *) wire [15:0] p0, p1, p2, wdt;
    (* anyseq *)   wire [3:0]  od;          // free every cycle: the host may rewrite it at any time
    (* anyconst *) wire [3:0]  inv, nrzi;
    (* anyconst *) wire [1:0]  usbcfg;      // USB helpers (bit stuffing, CRC width)
    (* anyconst *) wire        lsb_first;
    (* anyconst *) wire [7:0]  errvec, entry;

    reg init = 1'b1;
    always @(posedge clk) init <= 1'b0;
    always @* if (init) assume (!rst_n);      // start from reset

    wire [7:0] mem_addr, rx_data, pc, err_count, valid_count, err_pc;
    wire [3:0] lane_val, lane_oe;
    wire tx_full, rx_empty, err_latched, halted;
    wire [1:0] err_code; wire [15:0] err_tick; wire [2:0] err_lane;
    protoemu_engine #(.FIFO_AW(4), .FL(3), .PF(1), .LB(4)) dut (
        .clk(clk), .rst_n(rst_n), .run(run), .role(role), .p0(p0), .p1(p1), .p2(p2),
        .od(od), .inv(inv), .nrzi(nrzi), .usbcfg(usbcfg), .lsb_first(lsb_first), .errvec(errvec), .entry(entry),
        .wdt(wdt), .mem_addr(mem_addr), .mem_dout(mem_dout), .lane_in(lane_in),
        .lane_val(lane_val), .lane_oe(lane_oe), .tx_wr(tx_wr), .tx_data(tx_data),
        .tx_full(tx_full), .rx_rd(rx_rd), .rx_data(rx_data), .rx_empty(rx_empty), .pc(pc),
        .err_count(err_count), .valid_count(valid_count), .err_latched(err_latched),
        .err_code(err_code), .err_pc(err_pc), .err_tick(err_tick), .err_lane(err_lane),
        .halted(halted));
endmodule
`default_nettype wire
