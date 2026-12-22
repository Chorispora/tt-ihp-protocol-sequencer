# How it works

The chip stores up to sixteen 12-bit instruction words. A clocked host loads
instructions using dedicated inputs; eight bidirectional pins remain available
to the program. `rst_n=0` asynchronously invalidates every word and clears
status. `ena=0` removes output enables immediately and aborts at the next
rising clock edge; previously loaded instructions survive disable.

## Host interface

Set `ui_in[6:4]` and `ui_in[3:0]` before a rising clock edge. Each transaction
uses one rising edge with `ui_in[7]=1`, followed by at least one rising clock
edge with `ui_in[7]=0`. Take care to meet setup/hold requirements. Do not
drive the host asynchronously. A held strobe cannot repeat a command.

| Command | Name | Low nibble |
|---:|---|---|
| 0 | ADDR | Word index; discards any partial staged word |
| 1 | LO | Payload bits [3:0] |
| 2 | HI | Payload bits [7:4] |
| 3 | COMMIT | Opcode; requires both payload nibbles, auto-increments write address modulo 16 |
| 4 | RUN | First word's address |
| 5 | READ_LO | Select sample bits [3:0] on output |
| 6 | READ_HI | Select sample bits [7:4] on output |
| 7 | CLEAR | Clear done and fault |

`uo_out[7]` is a one-cycle ACK, `[6]` is busy, `[5]` is done,
`[4]` is fault, and `[3:0]` is the selected sample nibble.
Commands presented while busy are not acknowledged and do not take effect.
Incomplete commits set fault but do not change program RAM. RUN clears
done/fault and starts on the next rising clock edge. HALT retains the existing
pin state. Execution faults release all bidirectional outputs. Running off
the end of memory faults rather than wrapping.

| Opcode | Instruction | 8-bit operand |
|---:|---|---|
| 0 | HALT | Ignored; execution stops and sets done |
| 1 | OUT | Sets the output-value latch |
| 2 | WAIT | Skip this many additional rising edges before the next instruction |
| 3 | SAMPLE | Ignored; captures pin input after a two-stage synchronizer |
| 4 | DIR | One bit per bidirectional output enable, active high |
| 5 | OUT_TICK | Set output and hold until the next instruction after the configured tick interval |
| 6 | SET_TICK | Set interval in rising clock cycles; 0 is clamped to 1 |
| 7–15 | Reserved | Fault |

The program loads OUT before DIR when enabling outputs to avoid an unintended
transition. To emulate open drain, keep OUT low and toggle DIR; the physical
line needs an external pull-up. The sample register observes a synchronized
snapshot, not a guaranteed atomic capture of independent async signals.

# How to test

Run `./test/run.sh` with Icarus Verilog and vvp installed. The native bench
checks host protocol, WAIT, sample readback, reset, disable, unsafe control
transfers, UART TX, SPI TX and I²C START/STOP.

Install `test/requirements.txt` and run `python test/run_cocotb.py` for
independent receiver tests and an open-drain bus with passive pull-ups.
The same RTL instance switches UART → SPI → I²C after each reset/reload.
Two extra I²C transactions verify distinct data and address NACK behavior.
These are digital simulations, not gate-level, electrical, formal, or
comprehensive standards-conformance tests.

Run-to-HALT segments can be reloaded without resetting the pin latches.
The example SPI pauses SCLK low with CS asserted; the I²C tests use
clock-stable pauses between timed segments, including persistent open-drain
levels. ACK is sampled via SAMPLE and read by the host; v0 does not branch
automatically, implement arbitration or stretch sensing, or receive I²C data bytes.

# External hardware

An external synchronous host provides clock and command pins. Pull-ups are
required for external open-drain tests. No external programming device or
memory is needed apart from the host loading the instruction words.
