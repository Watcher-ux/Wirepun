// SPDX-FileCopyrightText: © 2026 Ansh Choubey
// SPDX-License-Identifier: Apache-2.0
// Runs 512 packets through the same harness in Icarus Verilog and prints the ones that break an
// assertion, for check.py --controls to hold against allpackets. The assertions are those of
// fv_prog.v, looked at once per clock, when everything has settled.
module replay;
    parameter CLOCKS = 380;
    reg clk = 0;
    reg [31:0] xa;
    integer t, e, packet;
    reg bad;
    fv_prog d (.clk(clk), .xa(xa));

    task look; if (d.rst_n) begin
        for (e = 0; e < 4; e = e + 1) if ((d.lane_oe[e*4 +: 4] & ~d.DECL) !== 0) bad = 1;
        if (d.lane_oe[2*4 +: 4] !== 0) bad = 1;                      // MON never drives
        if ((d.err_latched & d.RUN) !== 0) bad = 1;
        if (d.rx_rd[0] !== 0 || d.rx_rd[1] === 1'bx) bad = 1;
        if (d.rx_rd[1] === 1 && !(d.nrx[1] < d.EXP_B && (d.nrx[1] >= d.CHK_B ||
            d.rx_data[1*8 +: 8] === xa[(d.nrx[1] + d.BFROM)*8 +: 8]))) bad = 1;
        if (d.step >= d.DONE_BY && d.done !== 1) bad = 1;
    end endtask

    initial begin
        for (packet = 0; packet < 512; packet = packet + 1) begin
            xa = {packet[23:0], 8'h80};
            bad = 0;
            force d.step = 0;                                        // one clock in reset
            #1 clk = 1; #1 clk = 0; #1 release d.step;
            d.step = 0;
            for (t = 0; t < 4; t = t + 1) d.nrx[t] = 0;
            for (t = 0; t < CLOCKS; t = t + 1) begin
                #2 look;
                #2 clk = 1; #2 clk = 0;
            end
            if (bad) $display("broken: %06x", packet[23:0]);
        end
        $finish;
    end
endmodule
