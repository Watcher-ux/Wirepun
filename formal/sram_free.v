// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// Formal stand-in for the IHP SRAM macro (formal/top.sby): its output is free every
// cycle, so the top-level proofs hold whatever program rows the macro returns.
`default_nettype none
module RM_IHPSG13_1P_256x48_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [7:0]  A_ADDR,
    input  wire [47:0] A_DIN,
    input  wire        A_DLY,
    output wire [47:0] A_DOUT,
    input  wire [47:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [7:0]  A_BIST_ADDR,
    input  wire [47:0] A_BIST_DIN,
    input  wire [47:0] A_BIST_BM
);
    (* anyseq *) wire [47:0] f_any;
    assign A_DOUT = f_any;
endmodule
`default_nettype wire
