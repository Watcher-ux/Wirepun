// Replays the pins of one judged run (judge.py --dump) on the same Verilog in Icarus and compares every output on every clock.
`timescale 1ns/1ps
module tb;
  reg clk = 0, rst_n = 0; reg [7:0] ui, uio; reg [7:0] w_uo, w_out, w_oe; wire [7:0] uo, out, oe; integer f, n = 0, bad = 0;
  tt_um_watcher_protoemu_b dut(.ui_in(ui), .uo_out(uo), .uio_in(uio), .uio_out(out), .uio_oe(oe), .ena(1'b1), .clk(clk), .rst_n(rst_n));
  reg [1023:0] name;
  initial begin
    if (!$value$plusargs("pins=%s", name)) $finish; f = $fopen(name, "r");
    while ($fscanf(f, "%2h%2h%2h%2h%2h\n", ui, uio, w_uo, w_out, w_oe) == 5) begin
      rst_n = n >= 10; #5;
      if (n > 10 && {uo, out, oe} !== {w_uo, w_out, w_oe}) begin bad = bad + 1; if (bad < 4) $display("clock %0d: %h %h %h, recorded %h %h %h", n, uo, out, oe, w_uo, w_out, w_oe); end
      clk = 1; #5 clk = 0; n = n + 1;
    end
    $display("%0d clocks, %0d differ", n, bad); $finish;
  end
endmodule
