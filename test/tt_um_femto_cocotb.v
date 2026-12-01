`timescale 1ns/1ps

module tt_um_femto_cocotb (
    input  wire clk,
    input  wire rst_n,
    input  wire uart_rx,
    output wire uart_tx,
    input  wire flash_miso,
    output wire flash_mosi,
    output wire flash_cs_n,
    output wire flash_clk,
    input  wire ram_miso,
    output wire ram_mosi,
    output wire ram_cs_n,
    output wire ram_clk
);

wire [7:0] ui_in;
wire [7:0] uo_out;
wire [7:0] uio_out;
wire [7:0] uio_oe;

assign ui_in = {5'b00000, uart_rx, ram_miso, flash_miso};
assign flash_mosi = uo_out[0];
assign ram_mosi   = uo_out[1];
assign flash_cs_n = uo_out[2];
assign ram_cs_n   = uo_out[3];
assign ram_clk    = uo_out[4];
assign flash_clk  = uo_out[5];
assign uart_tx    = uo_out[7];

tt_um_femto dut (
`ifdef GL_TEST
    .VPWR(1'b1),
    .VGND(1'b0),
`endif
    .ui_in(ui_in),
    .uo_out(uo_out),
    .uio_in(8'h00),
    .uio_out(uio_out),
    .uio_oe(uio_oe),
    .ena(1'b1),
    .clk(clk),
    .rst_n(rst_n)
);

endmodule
