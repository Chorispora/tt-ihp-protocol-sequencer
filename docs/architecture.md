# Architecture and verification

## One sequencer, three software programs

The core has no UART, SPI, or I²C state machine. A host writes 16 × 12-bit
microinstructions through dedicated pins and tells the instruction sequencer
where to start. Every instruction is fetched from the same memory and uses
the same digital output, direction, wait, and input sample registers. Protocols
are software examples, not hardcoded decode paths.

```text
ui_in[7:0] -> nibble commands -> program memory + valid mask -> fetch/decode
                                           |                      |
                                           |              delay + tick registers
                                           |                      |
uo_out[7:0] <- ACK/busy/done/fault + sample <---- I/O values/directions -> uio[7:0]
                                      input via two sync stages <-'
```

- Each rising edge is either a host command, execution of an instruction, or
  a clock counted by the delay register. The external host uses full clocked
  strobe cycles with an intervening low cycle, observes ACK, and polls done.
- RUN and HALT allow safe segmented scripts on very small RAM. HALT keeps pin
  output and enable latches unchanged. Example segmentation never reloads
  during a UART frame; the SPI example holds SCLK low and CS selected between
  microprograms; the I²C example preserves the current levels during holds.
  These are digital protocol-preserving gaps, not guarantees against
  device-specific timeouts.
- There is no on-chip conditional branch, interrupt, autonomous response,
  or dual-ported RAM. Full-duplex SPI uses one microprogram per sampled bit;
  conditionals such as stopping on I²C NACK execute on the host.
- Invalid/illegal fetch or program-counter overflow ends the current program
  and releases outputs. Reset invalidates the program without needing to clear
  the instruction data bits. Do not assume a physical mux deselection retains
  memory: losing supply requires a reset and reload.
- The input has a two-flop synchronizer for ordinary digital pins. Sample during
  a stable input window; this is not an atomic bus synchronizer or an
  asynchronous high-speed edge-capture circuit. Host inputs are synchronous
  and require normal setup/hold. Use external I²C pull-ups and level adaptation
  if required by the board.
- See [instruction and pin reference](info.md) for the precise encoding and
  timing. Building an autonomous protocol engine would at minimum require
  conditional control flow and more buffered I/O; this version supplies a small
  tested baseline, not full contest functionality.

## Toolchain and sample code

Run from the repository root with Python 3.10+:

```sh
python -m host.examples assemble examples/uart_a6.seq
python -m host.examples uart 0x00 0xA6 0xFF --ticks 4
python -m host.examples spi 0x96 0xFF
python -m host.examples i2c 0x50 0xA6 0x73
```

The JSON output holds instruction words and per-edge load/strobe bytes for
each segment. Wait for HALT before loading the next segment. For
`sample_after_halt`, issue READ_LO and READ_HI. The static I²C JSON lists
the full nominal plan; for real transactions, call the host routine
`run_i2c_write`, which checks the sample and skips remaining bytes after
NACK before generating STOP.

`Loader` requires one asynchronous board adapter callback:
`await cycle(ui_byte)` drives the dedicated input ahead of a clock edge and
returns the dedicated output after that edge. The Cocotb suite includes the
actual simulator-backed adapter. The demo-board adapter itself is not built
or verified yet. The example wiring is UART TX on uio0; SPI nCS/SCLK/MOSI/MISO
on uio0/1/2/3; I²C SDA/SCL on uio0/1.

## Reproduction and evidence

```sh
python -m pip install -r test/requirements.txt
python test/run_cocotb.py
./test/run.sh
```

With Icarus 12.0 and Cocotb 2.1.0, the native suite passed 8 scenarios and
577 assertions. The separate Cocotb suite passed 5 tests, including:

| Test | Observable result |
|---|---|
| Reset and switch on one simulator instance | UART TX 0xA6, SPI TX 0x96, I²C write address 0x50/data 0xA6, ACK/ACK |
| I²C data NACK | Device ACKs A0 address, NACKs data 0x73; host stops rather than sending queued extra data |
| I²C address NACK | Unmatched 0x52 address only, NACK then STOP; queued data is not transmitted |
| Seed 20261223, multi-byte | UART 6 decoded bytes; SPI 5 independently driven bytes each direction, 40 edges and one CS interval; I²C one address and 5 data bytes, with 6 ACKs |
| Fault and clean recovery | Illegal opcode releases OE and cannot execute the following instruction; reset blocks stale fetch; UART reload succeeds |

See the included actual logs. Test peripherals respond to observed pin edges,
and expected payloads are checked after wire-level decoding or through the
sequencer's sampled value; the tests do not infer success from program
creation. Remaining verification includes broader randomized seeds, close
timing and hardware/system limits, electrical checks and gate-level regression.
