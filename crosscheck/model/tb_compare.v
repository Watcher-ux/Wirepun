// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// Drives the chip (tt_um_watcher_protoemu_b) from a script file and writes down what it
// does on every clock, for compare.py to hold against the Python model.
//
// The chip's Verilog is used as it is. The one shortcut: instead of bit-banging the host
// SPI port (16 clocks a bit), each host byte is put straight on the chip's internal byte
// bus, behind the SPI receiver. The SPI receiver itself is tested in test/test.py.
//
// Script, one command a line (numbers in hex):
//   1 0 0 0       reset
//   2 cmd ptr d   one host byte: command, address, data
//   3 cmd ptr d   the same, and this clock is recorded
//   4 n 0 0       run n clocks, recorded
//   5 uio ui 0    outside devices: pads held low (1 = low), ui_in[7:4] level; from now on
//   6 id 0 0      start of case `id`
//   7 e 0 0       read all bytes waiting in engine e's receive FIFO
//   8 cmd addr 0  start of a host transfer (sets the row address)
`default_nettype none
`timescale 1ns / 1ps
module tb_compare;
    reg clk = 0, rst_n = 0;
    reg [7:0] uio_low = 0, ui = 8'hF2;
    wire [7:0] uo_out, uio_out, uio_oe;
    wire [7:0] uio_in = ~((uio_oe & ~uio_out) | uio_low);     // pull-ups; any 0 wins
    tt_um_watcher_protoemu_b chip (.ui_in(ui), .uo_out(uo_out), .uio_in(uio_in),
        .uio_out(uio_out), .uio_oe(uio_oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));

    // the byte bus behind the SPI receiver
    reg [7:0] h_cmd = 0, h_addr = 0, h_ptr = 0, h_data = 0;
    reg h_wr = 0, h_rd = 0, h_start = 0;
    initial begin
        force chip.cmd = h_cmd;       force chip.addr = h_addr;    force chip.wr_ptr = h_ptr;
        force chip.wr_data = h_data;  force chip.wr_stb = h_wr;    force chip.rd_stb = h_rd;
        force chip.frame_start = h_start;
    end

    integer f, o, n, i, got;
    reg [31:0] op, a, b, c;
    reg [1023:0] script, trace;

    task tick; begin #5 clk = 1; #5 clk = 0; end endtask
    task show;    // the state after a clock edge
        $fwrite(o, "%h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h %h\n", uio_out, uio_oe, uo_out[7:4],
                chip.pc, chip.err_count, chip.valid_count, chip.err_latched, chip.halted,
                chip.err_code, chip.err_pc, chip.err_tick, chip.err_lane,
                chip.rx_level, chip.tx_level, chip.edit_count, chip.probe_edges, chip.probe_gap);
    endtask

    initial begin
        if (!$value$plusargs("script=%s", script)) $finish;
        if (!$value$plusargs("trace=%s", trace)) $finish;
        f = $fopen(script, "r"); o = $fopen(trace, "w");
        while (!$feof(f)) begin
            got = $fscanf(f, "%h %h %h %h\n", op, a, b, c);
            if (got == 4) case (op)
                1: begin release chip.bridge; rst_n = 0; h_wr = 0; h_rd = 0; h_start = 0; tick; tick; rst_n = 1; tick; tick; end
                2, 3: begin
                    h_cmd = a; h_ptr = b; h_addr = b; h_data = c; h_wr = 1; tick; h_wr = 0;
                    if (op == 3) show;
                end
                4: for (n = 0; n < a; n = n + 1) begin tick; show; end
                5: begin uio_low = a; ui[7:4] = b; end
                6: $fwrite(o, "case %0d\n", a);
                7: begin
                    force chip.bridge = 0;      // or it would carry the bytes off while we read
                    h_cmd = 8'h05; h_addr = a; $fwrite(o, "rx %0d", a); #1;
                    for (i = 0; i < 17 && !chip.rx_empty[a]; i = i + 1) begin
                        $fwrite(o, " %h", chip.rx_data[a*8 +: 8]);
                        h_rd = 1; tick; h_rd = 0; #1;
                    end
                    $fwrite(o, "\n");
                end
                8: begin h_cmd = a; h_addr = b; h_start = 1; tick; h_start = 0; end
            endcase
        end
        $fclose(o);
        $finish;
    end
endmodule
`default_nettype wire
