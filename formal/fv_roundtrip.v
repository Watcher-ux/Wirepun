// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// P1 round trip (formal/roundtrip.sby): the chip's 4-engine cluster with its shared
// program memory (two blocks of 2 engines, fixed turns of 2, FL = 3) runs the UART program from asm/programs/uart.pasm.
// Engine 0 is the talker (role A), engine 1 the listener (role B), engines 2-3 stopped.
// The host pushes ONE byte d (any of the 256 values: anyconst) into engine 0's TX FIFO;
// both engines use the same period P0 = P, any value from 4 to 8 (anyconst).
// Bounded proof: within the depth, the byte engine 1 stores is exactly d, and neither
// engine ever raises an error. A cover shows the byte does arrive inside the depth.
`default_nettype none
module fv_roundtrip (input wire clk);
    localparam NENG = 4;
    (* anyconst *) wire [7:0] d;
    reg [47:0] rom [0:255];
    initial $readmemh("uart.mem", rom);   // asm/programs/uart.pasm, padded to 256 rows

    reg [7:0] step = 0;
    always @(posedge clk) if (step != 8'hFF) step <= step + 1'b1;
    wire rst_n = (step != 0);
    wire [NENG-1:0] run = (step >= 2) ? 4'b0011 : 4'b0000;
    wire [NENG-1:0] tx_wr = (step == 1) ? 4'b0001 : 4'b0000;   // preload while stopped

    // the SRAM: registered read of the address on prog_addr, every cycle
    // two blocks, one image each (both hold the same rows here)
    wire [15:0] prog_addr;
    reg [95:0] prog_data = 0;
    always @(posedge clk) prog_data <= {rom[prog_addr[15:8]], rom[prog_addr[7:0]]};

    // one shared lane 0, pulled up; each engine either drives it or releases it
    wire [NENG*4-1:0] lane_val, lane_oe;
    wire bus = (!lane_oe[0] | lane_val[0]) & (!lane_oe[4] | lane_val[4]);
    wire [NENG*4-1:0] lane_in = {4'hF, 4'hF, 3'h7, bus, 3'h7, bus};

    wire [NENG-1:0] tx_full, rx_empty, err_latched, halted;
    wire [NENG*8-1:0] rx_data, pc, err_count, valid_count, err_pc;
    wire [NENG*2-1:0] err_code; wire [NENG*16-1:0] err_tick; wire [NENG*3-1:0] err_lane;
    wire [7:0] edit_count;
    (* anyconst *) wire [15:0] P;              // any bit time from 9 to 13 cycles (P + FL)
    always @* assume (P >= 16'd4 && P <= 16'd8);
    protoemu_hcore #(.DEPTH(256), .AW(8), .FIFO_AW(4), .EXT_MEM(1)) cl (
        .clk(clk), .rst_n(rst_n), .mem_we(2'b0), .mem_waddr(8'd0), .mem_wdata(48'd0),
        .prog_addr(prog_addr), .prog_data(prog_data),
        .run(run), .role({2'd2, 2'd2, 2'd1, 2'd0}),
        .p0({4{P}}), .p1({4{P}}), .p2({4{P}}), .wdt({4{16'd4000}}),
        .od(16'd0), .inv(16'd0), .nrzi(16'd0), .usbcfg(8'd0), .lsb_first(4'hF), .errvec(32'd0), .entry(32'd0),
        .lane_in(lane_in), .lane_val(lane_val), .lane_oe(lane_oe),
        .bridge(4'd0), .edit_en(1'b0), .edit_m(8'd0), .edit_k(8'd0), .edit_r(8'd0),
        .edit_clr(1'b0), .edit_count(edit_count),
        .tx_wr(tx_wr), .tx_data(d), .tx_full(tx_full), .rx_rd(4'd0), .rx_data(rx_data),
        .rx_empty(rx_empty), .pc(pc), .err_count(err_count), .valid_count(valid_count),
        .err_pc(err_pc), .err_latched(err_latched), .halted(halted), .err_code(err_code),
        .err_tick(err_tick), .err_lane(err_lane));

    always @* if (rst_n) begin
        assert (!err_latched[0] && !err_latched[1]);
        if (!rx_empty[1]) assert (rx_data[15:8] == d);
    end
`ifdef REACH
    // non-vacuity: this must FAIL (the byte does arrive inside the depth)
    always @* if (rst_n) assert (rx_empty[1]);
`endif
endmodule
`default_nettype wire
