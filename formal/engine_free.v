// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// Formal stand-in for protoemu_engine (formal/cluster.sby): every output, pc included,
// is free every cycle. The fetch-turn proof then holds for ANY pc sequence, which covers
// every program, jump, error and restart the real engine can make.
`default_nettype none
module protoemu_engine #(parameter FIFO_AW = 2, parameter FL = 2, parameter PF = 0, parameter LB = 0) (
    input  wire        clk, rst_n, run,
    input  wire [1:0]  role,
    input  wire [15:0] p0, p1, p2,
    input  wire [3:0]  od, inv, nrzi,
    input  wire [1:0]  usbcfg,
    input  wire        lsb_first,
    input  wire [7:0]  errvec, entry,
    input  wire [15:0] wdt,
    output wire [7:0]  mem_addr,
    input  wire [47:0] mem_dout,
    input  wire [3:0]  lane_in,
    output wire [3:0]  lane_val, lane_oe,
    input  wire        tx_wr,
    input  wire [7:0]  tx_data,
    output wire        tx_full,
    input  wire        rx_rd,
    output wire [7:0]  rx_data,
    output wire        rx_empty,
    output wire [FIFO_AW:0] tx_level, rx_level,
    output wire [7:0]  pc, err_count, valid_count,
    output wire        err_latched,
    output wire [1:0]  err_code,
    output wire [7:0]  err_pc,
    output wire [15:0] err_tick,
    output wire [2:0]  err_lane,
    output wire        halted
);
    (* anyseq *) wire [7:0]  f_pc, f_rx, f_ec, f_vc, f_ep;
    (* anyseq *) wire [3:0]  f_lv, f_oe;
    (* anyseq *) wire [15:0] f_et;
    (* anyseq *) wire [2:0]  f_el;
    (* anyseq *) wire [1:0]  f_cd;
    (* anyseq *) wire        f_tf, f_re, f_lt, f_h;
    (* anyseq *) wire [FIFO_AW:0] f_tl, f_rl;
    assign tx_level = f_tl; assign rx_level = f_rl;
    assign pc = f_pc; assign mem_addr = f_pc; assign rx_data = f_rx; assign err_count = f_ec;
    assign valid_count = f_vc; assign err_pc = f_ep; assign lane_val = f_lv; assign lane_oe = f_oe;
    assign err_tick = f_et; assign err_lane = f_el; assign err_code = f_cd; assign tx_full = f_tf;
    assign rx_empty = f_re; assign err_latched = f_lt; assign halted = f_h;
endmodule
`default_nettype wire
