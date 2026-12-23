// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// P11 I2C round trip (formal/i2c.sby): the chip's 4-engine cluster with its shared program
// memory (two blocks of 2 engines, fixed turns of 2, FL = 3) runs asm/programs/i2c_write.pasm on open-drain SCL and SDA.
// Engine 0 is the controller (role A), engine 1 the target (role B), engine 2 a sniffer
// (MON), engine 3 stopped. The host preloads the controller with two bytes, x (address+W)
// and y (data), any values (anyconst); all engines use P0 = P, 4 or 5 (anyconst).
// Bounded proof: START, 2 bytes each ACKed by the target, STOP, with no engine raising an
// error (the controller and the sniffer check every ACK and the framing); the target and
// the sniffer each store exactly x then y, nothing more. The harness reads each RX FIFO
// as soon as a byte arrives, so the second byte is checked too.
`default_nettype none
module fv_i2c (input wire clk);
    localparam NENG = 4;
    (* anyconst *) wire [7:0] x, y;
    reg [47:0] rom [0:255];
    initial $readmemh("i2c_write.mem", rom);   // asm/programs/i2c_write.pasm, padded

    reg [9:0] step = 0;
    always @(posedge clk) if (step != 10'h3FF) step <= step + 1'b1;
    wire rst_n = (step != 0);
    wire [NENG-1:0] run = (step >= 3) ? 4'b0111 : 4'b0000;
    wire [NENG-1:0] tx_wr = (step == 1 || step == 2) ? 4'b0001 : 4'b0000;
    wire [7:0] tx_data = (step == 1) ? x : y;

    // two blocks, one image each (both hold the same rows here)
    wire [15:0] prog_addr;
    reg [95:0] prog_data = 0;
    always @(posedge clk) prog_data <= {rom[prog_addr[15:8]], rom[prog_addr[7:0]]};

    // open-drain SCL (lane 0) and SDA (lane 1) with pull-ups, shared by all engines
    wire [NENG*4-1:0] lane_val, lane_oe;
    wire [3:0] bus = (~lane_oe[3:0] | lane_val[3:0]) & (~lane_oe[7:4] | lane_val[7:4]) &
                     (~lane_oe[11:8] | lane_val[11:8]);
    wire [NENG*4-1:0] lane_in = {4'hF, bus, bus, bus};

    // pop every received byte at once and count them
    wire [NENG-1:0] tx_full, rx_empty, err_latched, halted;
    wire [NENG-1:0] rx_rd = {1'b0, ~rx_empty[2], ~rx_empty[1], 1'b0} & {4{rst_n}};
    reg [1:0] n_t = 0, n_m = 0;
    always @(posedge clk) begin
        if (rst_n && !rx_empty[1]) n_t <= n_t + 1'b1;
        if (rst_n && !rx_empty[2]) n_m <= n_m + 1'b1;
    end

    wire [NENG*8-1:0] rx_data, pc, err_count, valid_count, err_pc;
    wire [NENG*2-1:0] err_code; wire [NENG*16-1:0] err_tick; wire [NENG*3-1:0] err_lane;
    wire [7:0] edit_count;
    (* anyconst *) wire [15:0] P;
    always @* assume (P >= 16'd4 && P <= 16'd5);
`ifdef REACH
    always @* assume (P == 16'd5);
`endif
    protoemu_hcore #(.DEPTH(256), .AW(8), .FIFO_AW(4), .EXT_MEM(1)) cl (
        .clk(clk), .rst_n(rst_n), .mem_we(2'b0), .mem_waddr(8'd0), .mem_wdata(48'd0),
        .prog_addr(prog_addr), .prog_data(prog_data),
        .run(run), .role({2'd2, 2'd2, 2'd1, 2'd0}),
        .p0({4{P}}), .p1({4{P}}), .p2({4{P}}), .wdt({4{16'd4000}}),
        .od(16'h3333), .inv(16'd0), .nrzi(16'd0), .usbcfg(8'd0), .lsb_first(4'h0),
        .errvec({8'd19, 8'd19, 8'd19, 8'd15}), .entry(32'd0),
        .lane_in(lane_in), .lane_val(lane_val), .lane_oe(lane_oe),
        .bridge(4'd0), .edit_en(1'b0), .edit_m(8'd0), .edit_k(8'd0), .edit_r(8'd0),
        .edit_clr(1'b0), .edit_count(edit_count),
        .tx_wr(tx_wr), .tx_data(tx_data), .tx_full(tx_full), .rx_rd(rx_rd), .rx_data(rx_data),
        .rx_empty(rx_empty), .pc(pc), .err_count(err_count), .valid_count(valid_count),
        .err_pc(err_pc), .err_latched(err_latched), .halted(halted), .err_code(err_code),
        .err_tick(err_tick), .err_lane(err_lane));

    always @* if (rst_n) begin
        assert (!err_latched[0] && !err_latched[1] && !err_latched[2]);
        if (!rx_empty[1]) assert (n_t < 2 && rx_data[15:8]  == (n_t == 0 ? x : y));
        if (!rx_empty[2]) assert (n_m < 2 && rx_data[23:16] == (n_m == 0 ? x : y));
        assert (rx_empty[0]);                         // the controller stores nothing
    end
`ifdef REACH
    // non-vacuity: must FAIL (both bytes reach the target and the sniffer, and the
    // controller finishes the STOP and counts its frame, inside the depth)
    always @* if (rst_n) assert (!(n_t == 2 && n_m == 2 && valid_count[7:0] == 8'd1));
`endif
endmodule
`default_nettype wire
