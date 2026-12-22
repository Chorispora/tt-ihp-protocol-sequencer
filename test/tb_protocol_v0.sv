`timescale 1ns/1ps
`default_nettype none
module tb;
    reg clk = 0;
    always #5 clk = !clk;
    reg ena = 1, rst_n = 1;
    reg [7:0] ui = 0, pins_in = 0;
    wire [7:0] status, pins_out, pins_oe;
    tt_um_chorispora_protocol_v0 dut (
        .ui_in(ui), .uo_out(status), .uio_in(pins_in), .uio_out(pins_out),
        .uio_oe(pins_oe), .ena(ena), .clk(clk), .rst_n(rst_n)
    );
    integer scenarios = 0;
    integer assertions = 0;
    integer j;
    reg [7:0] spi_word = 8'h96, spi_shift = 8'h00;
    reg spi_capture = 0;
    integer spi_bits = 0;
    // Mode 0 behavioral receiver: sample on SCLK rising edge while selected.
    always @(posedge pins_out[1]) begin
        if (spi_capture && pins_oe[2:0] === 3'b111 && !pins_out[0]) begin
            spi_shift = {spi_shift[6:0], pins_out[2]};
            spi_bits = spi_bits + 1;
        end
    end
    wire i2c_sda = pins_oe[0] ? pins_out[0] : 1'b1;
    wire i2c_scl = pins_oe[1] ? pins_out[1] : 1'b1;
    reg [9:0] uart_frame = {1'b1, 8'hA6, 1'b0};

    task step; begin @(posedge clk); #1; end endtask
    task check;
        input condition;
        input [8*112-1:0] description;
        begin
            assertions = assertions + 1;
            if (condition !== 1'b1) $fatal(1, "t=%0t: %0s", $time, description);
        end
    endtask
    task pass;
        input [8*100-1:0] name;
        begin scenarios = scenarios + 1; $display("PASS %0s", name); end
    endtask
    task reset;
        begin
            @(negedge clk); rst_n=0; ui=0;
            #1; check(status===0 && pins_oe===0, "reset must immediately silence pins and status");
            step();
            @(negedge clk); rst_n=1; step();
        end
    endtask
    task cmd;
        input [2:0] op;
        input [3:0] value;
        input expected_ack;
        begin
            @(negedge clk); ui={1'b1,op,value}; step();
            check(status[7]===expected_ack, "expected command ACK value");
            @(negedge clk); ui=0; step();
            check(status[7]===0, "ACK must be a single cycle");
        end
    endtask
    task wr;
        input [3:0] a;
        input [3:0] op;
        input [7:0] value;
        begin
            cmd(0,a,1); cmd(1,value[3:0],1); cmd(2,value[7:4],1); cmd(3,op,1);
        end
    endtask

    initial begin
        reset();
        cmd(0,4'h9,1); cmd(1,4'ha,1); cmd(3,4'h0,0);
        check(status[4], "incomplete write must report a fault");
        cmd(7,0,1); check(status[5:4]===0, "clear status");
        cmd(4,9,1);
        check(status[6:4]===3'b001 && pins_oe===0, "unwritten slot rejects start");
        pass("reset, incomplete instruction write and unwritten slot");

        reset();
        @(negedge clk); ui={1'b1,3'd0,4'h3};
        step(); check(status[7], "strobe rising edge accepted");
        repeat(3) begin step(); check(!status[7], "held strobe not accepted twice"); end
        @(negedge clk); ui=0; step();
        cmd(1,4'h5,1); cmd(2,4'ha,1); cmd(3,4'h1,1);
        cmd(1,4'h0,1); cmd(2,4'h0,1); cmd(3,4'h0,1);
        cmd(4,3,1); check(pins_out===8'ha5, "write/program execution");
        step(); check(status[6:4]===3'b010, "auto-increment wrote next HALT");
        pass("command strobe and sequential memory writes");

        reset();
        wr(0,1,8'ha5); wr(1,4,8'hf0); wr(2,2,3);
        wr(3,1,8'h5a); wr(4,3,0); wr(5,0,0);
        pins_in=8'hc3;
        cmd(4,0,1);
        check(pins_out===8'ha5 && pins_oe===0, "OUT latch before DIR");
        step(); check(pins_oe===8'hf0, "DIR sets exact output mask");
        step();
        repeat(3) begin step(); check(pins_out===8'ha5, "WAIT preserves pins for full count"); end
        step(); check(pins_out===8'h5a, "next OUT executes after WAIT");
        step(); step(); check(status[6:4]===3'b010, "HALT sets done without fault");
        cmd(5,0,1); check(status[3:0]===4'h3, "sample low nibble");
        cmd(6,0,1); check(status[3:0]===4'hc, "sample high nibble");
        pass("OUT, DIR, exact WAIT and sampled pin readback");

        reset();
        wr(0,4,8'h02); wr(1,2,8'h20); wr(2,0,0);
        cmd(4,0,1);
        cmd(0,9,0);
        check(status[6] && pins_oe===8'h02, "writes refused while busy");
        @(negedge clk); ena=0; #1;
        check(status===0 && pins_oe===0, "disable releases I/O immediately");
        step();
        @(negedge clk); ena=1; step();
        check(status[6:4]===0 && pins_oe===0, "disable aborts run");
        cmd(4,0,1); check(status[6] && pins_oe===8'h02, "disable retains loaded program");
        reset();
        cmd(4,0,1); check(status[4] && pins_oe===0, "reset invalidates program");
        pass("busy rejection, safe abort, and reset invalidates memory");

        reset(); wr(15,4,8'h01);
        cmd(4,15,1); check(pins_oe===1, "last legal address executes");
        step(); check(status[6:4]===3'b001 && pins_oe===0, "no address wrap");
        reset(); wr(0,4,1); wr(1,4'hf,0);
        cmd(4,0,1); step();
        check(status[6:4]===3'b001 && pins_oe===0, "illegal opcode releases pins");
        pass("out-of-bounds and illegal opcode fail safe");

        reset();
        wr(0,1,1); wr(1,4,1); wr(2,6,4);
        for (j=0; j<10; j=j+1) wr(4'd3+j[3:0],5,{7'b0,uart_frame[j]});
        wr(13,0,0);
        cmd(4,0,1); step();
        check(pins_oe===1 && pins_out[0]===1, "UART TX starts idle high");
        step(); step();
        for (j=0; j<40; j=j+1) begin
            check(status[6] && pins_oe===1 && pins_out[0]===uart_frame[j/4],
                  "UART 8N1 start, LSB-first data and stop at four clocks/bit");
            if(j!=39) step();
        end
        step();
        check(status[6:4]===3'b010 && pins_out[0]===1, "UART completes and retains idle high");
        pass("actual UART TX 8N1 0xA6 at four clocks per bit");
        reset();
        wr(0,1,1); wr(1,4,7);
        for(j=0;j<4;j=j+1) begin
            wr(4'd2+j[3:0]*2,1,{5'b0,spi_word[7-j],2'b00});
            wr(4'd3+j[3:0]*2,1,{5'b0,spi_word[7-j],2'b10});
        end
        wr(10,1,{5'b0,spi_word[4],2'b00}); wr(11,0,0);
        spi_capture=1;
        cmd(4,0,1); repeat(11) step();
        check(status[5] && spi_bits==4 && pins_out[1:0]===2'b00,
              "SPI mode 0 first half pauses with CS asserted and SCLK low");
        for(j=0;j<4;j=j+1) begin
            wr(j[3:0]*2,1,{5'b0,spi_word[3-j],2'b00});
            wr(4'd1+j[3:0]*2,1,{5'b0,spi_word[3-j],2'b10});
        end
        wr(8,1,{5'b0,spi_word[0],2'b00});
        wr(9,1,{5'b0,spi_word[0],2'b01}); wr(10,0,0);
        check(spi_bits==4 && pins_out[1:0]===2'b00, "host reloading keeps SPI CS and clock stable");
        cmd(4,0,1); repeat(10) step(); spi_capture=0;
        check(status[5] && spi_bits==8 && spi_shift===spi_word && pins_out[1:0]===2'b01,
              "SPI receiver recovers MSB-first byte and CS deasserts afterwards");
        pass("actual SPI mode 0 TX 0x96 with behavioral receiver");

        reset(); wr(0,1,0); wr(1,4,1); wr(2,4,3); wr(3,4,1); wr(4,4,0); wr(5,0,0);
        cmd(4,0,1);
        check(i2c_scl && i2c_sda && pins_oe===0, "I2C pull-ups hold idle");
        step(); check(i2c_scl && !i2c_sda && pins_out===0, "I2C START SDA falls while SCL high");
        step(); check(!i2c_scl && !i2c_sda && pins_out===0, "I2C low clock phase");
        step(); check(i2c_scl && !i2c_sda && pins_out===0, "I2C SCL released before STOP");
        step(); check(i2c_scl && i2c_sda && pins_oe===0, "I2C STOP by releasing SDA, never driving high");
        step(); check(status[5], "I2C program halts");
        pass("I2C open-drain START and STOP transitions");
        $display("RESULT scenarios=%0d assertions=%0d", scenarios, assertions);
        $finish;
    end
    initial begin #100000; $fatal(1,"timeout"); end
endmodule
`default_nettype wire
