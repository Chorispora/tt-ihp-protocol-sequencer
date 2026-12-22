`timescale 1ns/1ps
`default_nettype none
module tb_protocol_cocotb;
    reg clk, ena, rst_n, i2c_mode, slave_pulls_sda;
    reg [7:0] ui_in, ext_in;
    wire [7:0] uo_out, uio_out, uio_oe;
    tri1 sda, scl;
    assign sda = uio_oe[0] ? uio_out[0] : 1'bz;
    assign sda = slave_pulls_sda ? 1'b0 : 1'bz;
    assign scl = uio_oe[1] ? uio_out[1] : 1'bz;
    wire [7:0] seen_pins = i2c_mode ? {6'b0, scl, sda} : ext_in;

    tt_um_chorispora_protocol_v0 dut (
        .ui_in(ui_in), .uo_out(uo_out), .uio_in(seen_pins), .uio_out(uio_out),
        .uio_oe(uio_oe), .ena(ena), .clk(clk), .rst_n(rst_n)
    );
endmodule
`default_nettype wire
