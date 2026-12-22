/* SPDX-License-Identifier: Apache-2.0 */
`timescale 1ns/1ps
`default_nettype none
module tt_um_chorispora_protocol_v0(
    input wire [7:0] ui_in, output wire [7:0] uo_out,
    input wire [7:0] uio_in, output wire [7:0] uio_out,
    output wire [7:0] uio_oe, input wire ena, clk, rst_n
);
    reg [11:0] program_mem [0:15];
    reg [15:0] valid;
    reg [3:0] address;
    reg [7:0] staging;
    reg [1:0] staged;
    reg [4:0] pc;
    reg [7:0] delay_cycles, bit_ticks;
    reg [7:0] pin_value, pin_dir, in_sync1, in_sync2, sampled;
    reg ack, busy, done, fault, seen, high_half;
    wire [11:0] word = program_mem[pc[3:0]];
    wire [7:0] payload = word[7:0];
    wire [3:0] nibble = ui_in[3:0];
    assign uio_out = (ena && rst_n) ? pin_value : 8'h00;
    assign uio_oe = (ena && rst_n) ? pin_dir : 8'h00;
    assign uo_out = (ena && rst_n) ?
        {ack, busy, done, fault, high_half ? sampled[7:4] : sampled[3:0]} : 8'h00;

    // Memory data has no reset; the valid mask prevents executing stale words.
    always @(posedge clk) begin
        if (rst_n && ena && !busy && ui_in[7] && !seen && ui_in[6:4] == 3'd3 && (&staged))
            program_mem[address] <= {nibble, staging};
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            valid <= 16'b0;
            address <= 0;
            staging <= 0;
            staged <= 0;
            pc <= 0;
            delay_cycles <= 0;
            bit_ticks <= 1;
            pin_value <= 0;
            pin_dir <= 0;
            in_sync1 <= 0;
            in_sync2 <= 0;
            sampled <= 0;
            ack <= 0;
            busy <= 0;
            done <= 0;
            fault <= 0;
            seen <= 0;
            high_half <= 0;
        end else begin
            ack <= 0;
            seen <= ui_in[7];
            in_sync1 <= uio_in;
            in_sync2 <= in_sync1;
            if (!ena) begin
                pin_dir <= 0;
                pin_value <= 0;
                staged <= 0;
                busy <= 0;
                done <= 0;
                fault <= 0;
            end else if (busy) begin
                if (delay_cycles != 0)
                    delay_cycles <= delay_cycles - 1'b1;
                else if (pc[4] || !valid[pc[3:0]]) begin
                    busy <= 0;
                    fault <= 1;
                    pin_dir <= 0;
                end else begin
                    pc <= pc + 1'b1;
                    case (word[11:8])
                        4'h0: begin busy <= 0; done <= 1; end  // HALT
                        4'h1: pin_value <= payload;             // OUT
                        4'h2: delay_cycles <= payload;          // WAIT
                        4'h3: sampled <= in_sync2;              // SAMPLE
                        4'h4: pin_dir <= payload;               // DIR
                        4'h5: begin                             // OUT_TICK
                            pin_value <= payload;
                            delay_cycles <= bit_ticks - 1'b1;
                        end
                        4'h6: bit_ticks <= (payload == 0) ? 8'd1 : payload;
                        default: begin busy <= 0; fault <= 1; pin_dir <= 0; end
                    endcase
                end
            end else if (ui_in[7] && !seen) begin
                ack <= 1;
                case (ui_in[6:4])
                    3'd0: begin address <= nibble; staged <= 0; end
                    3'd1: begin staging[3:0] <= nibble; staged[0] <= 1; end
                    3'd2: begin staging[7:4] <= nibble; staged[1] <= 1; end
                    3'd3: begin
                        if (&staged) begin
                            valid[address] <= 1;
                            address <= address + 1'b1;
                            staged <= 0;
                        end else begin
                            ack <= 0;
                            fault <= 1;
                        end
                    end
                    3'd4: begin
                        pc <= {1'b0,nibble};
                        busy <= 1;
                        done <= 0;
                        fault <= 0;
                        delay_cycles <= 0;
                        bit_ticks <= 1;
                    end
                    3'd5: high_half <= 0;
                    3'd6: high_half <= 1;
                    3'd7: begin done <= 0; fault <= 0; end
                endcase
            end
        end
    end
endmodule
`default_nettype wire
