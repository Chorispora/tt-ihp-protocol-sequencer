# Verification and AI disclosure

This independent prototype is a generic pin instruction sequencer, not
three dedicated controllers. The standard RTL suites exercise the design
through its Tiny Tapeout pin interface. The native SystemVerilog bench
checks host strobes, staged writes, unwritten and reserved instructions,
program counter overflow, output release, wait counts and sampled pins.
The separate Cocotb suite uses independent receiver models that react to
pin transitions and runs the documented Python assembler and host loader.

| Evidence | Verified result |
|---|---|
| Native Icarus regression | 8 scenarios, 577 assertions |
| Cocotb on Icarus | 5 passed, 0 failed, 0 skipped |
| One reset/reload sequence | UART TX; SPI TX; I²C write on the same DUT |
| Seed 20261223 | 6 UART bytes; 5 SPI bytes each direction with 40 rising edges across one CS; I²C address and 5 written data bytes |
| SPI MISO path | External model drives MISO according to bus events; the SAMPLE instruction recovers all 40 bits |
| I²C negative cases | Address and data NACKs tested, queued data not transmitted, STOP observed |
| Fault and recovery | Reserved opcode released enables with no fall-through; reset blocked stale fetch and UART reload succeeded |

See the checked simulation logs and reproduction steps in this repository.
Digital simulation of observed tests does not establish electrical limits,
maximum chip speed, or full bus conformance. The host reacts to I²C ACK;
the RTL does not implement I²C read, stretch, arbitration, or conditional
control flow. Gate-level results and GDS, where separately reported, do not
substitute for passing official Tiny Tapeout precheck.

## AI use

An OpenAI coding agent helped design and implement the pin sequencer,
instruction interface, and example host tool; build deterministic and seeded
verification; run the simulators and interpret the observed results; and
draft the architecture and verification notes. The validation statements
are scoped to actual executed checks. No human design review, physical
sign-off, or silicon validation is implied.
