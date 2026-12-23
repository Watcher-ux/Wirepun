// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// P10 SPI round trip (formal/spi.sby): the chip's 4-engine cluster with its shared program
// memory (two blocks of 2 engines, fixed turns of 2, FL = 3) runs asm/programs/spi_mode0.pasm. Engine 0 is the controller
// (role A), engine 1 the peripheral (role B), engine 2 a sniffer (MON), engine 3 stopped,
// all on one 4-lane bus (cs, sck, mosi, miso). The host preloads ONE byte into each TX FIFO:
// a for the controller, b for the peripheral (any values: anyconst), and every engine uses
// the same period P0 = P, any value from 4 to 6 (anyconst).
// Bounded proof: no engine ever raises an error; whatever the controller stores is b, what
// the peripheral stores is a, and the sniffer's first byte is a (MOSI). A full-duplex frame
// in both directions at once, for all 65,536 byte pairs.
`default_nettype none
module fv_spi (input wire clk);
    localparam NENG = 4;
    (* anyconst *) wire [7:0] a, b;
    reg [47:0] rom [0:255];
    initial $readmemh("spi_mode0.mem", rom);   // asm/programs/spi_mode0.pasm, padded

    reg [8:0] step = 0;
    always @(posedge clk) if (step != 9'h1FF) step <= step + 1'b1;
    wire rst_n = (step != 0);
    wire [NENG-1:0] run = (step >= 3) ? 4'b0111 : 4'b0000;
    // preload while stopped (the host writes one FIFO per cycle): a, then b
    wire [NENG-1:0] tx_wr = (step == 1) ? 4'b0001 : (step == 2) ? 4'b0010 : 4'b0000;
    wire [7:0] tx_data = (step == 1) ? a : b;

    // two blocks, one image each (both hold the same rows here)
    wire [15:0] prog_addr;
    reg [95:0] prog_data = 0;
    always @(posedge clk) prog_data <= {rom[prog_addr[15:8]], rom[prog_addr[7:0]]};

    // one shared 4-lane bus, pulled up; each lane is low if any engine drives it low
    wire [NENG*4-1:0] lane_val, lane_oe;
    wire [3:0] bus = (~lane_oe[3:0] | lane_val[3:0]) & (~lane_oe[7:4] | lane_val[7:4]) &
                     (~lane_oe[11:8] | lane_val[11:8]);
    wire [NENG*4-1:0] lane_in = {4'hF, bus, bus, bus};

    wire [NENG-1:0] tx_full, rx_empty, err_latched, halted;
    wire [NENG*8-1:0] rx_data, pc, err_count, valid_count, err_pc;
    wire [NENG*2-1:0] err_code; wire [NENG*16-1:0] err_tick; wire [NENG*3-1:0] err_lane;
    wire [7:0] edit_count;
    (* anyconst *) wire [15:0] P;
    always @* assume (P >= 16'd4 && P <= 16'd6);
`ifdef REACH
    always @* assume (P == 16'd6);   // the slowest case must also finish inside the depth
`endif
    protoemu_hcore #(.DEPTH(256), .AW(8), .FIFO_AW(4), .EXT_MEM(1)) cl (
        .clk(clk), .rst_n(rst_n), .mem_we(2'b0), .mem_waddr(8'd0), .mem_wdata(48'd0),
        .prog_addr(prog_addr), .prog_data(prog_data),
        .run(run), .role({2'd2, 2'd2, 2'd1, 2'd0}),
        .p0({4{P}}), .p1({4{P}}), .p2({4{P}}), .wdt({4{16'd4000}}),
        .od(16'd0), .inv(16'd0), .nrzi(16'd0), .usbcfg(8'd0), .lsb_first(4'h0), .errvec(32'd0), .entry(32'd0),
        .lane_in(lane_in), .lane_val(lane_val), .lane_oe(lane_oe),
        .bridge(4'd0), .edit_en(1'b0), .edit_m(8'd0), .edit_k(8'd0), .edit_r(8'd0),
        .edit_clr(1'b0), .edit_count(edit_count),
        .tx_wr(tx_wr), .tx_data(tx_data), .tx_full(tx_full), .rx_rd(4'd0), .rx_data(rx_data),
        .rx_empty(rx_empty), .pc(pc), .err_count(err_count), .valid_count(valid_count),
        .err_pc(err_pc), .err_latched(err_latched), .halted(halted), .err_code(err_code),
        .err_tick(err_tick), .err_lane(err_lane));

    always @* if (rst_n) begin
        assert (!err_latched[0] && !err_latched[1] && !err_latched[2]);
        if (!rx_empty[0]) assert (rx_data[7:0]   == b);   // controller got the peripheral's byte
        if (!rx_empty[1]) assert (rx_data[15:8]  == a);   // peripheral got the controller's byte
        if (!rx_empty[2]) assert (rx_data[23:16] == a);   // sniffer: MOSI first
    end
`ifdef REACH
    // non-vacuity: must FAIL (all three receive inside the depth)
    always @* if (rst_n) assert (rx_empty[0] || rx_empty[1] || rx_empty[2]);
`endif
endmodule
`default_nettype wire
