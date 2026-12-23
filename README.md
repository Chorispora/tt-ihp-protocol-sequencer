# Programmable protocol sequencer v0

An RTL prototype using the 8 dedicated input, 8 dedicated output and 8 bidirectional pin interface from the Tiny Tapeout IHP Verilog template, revision `3b87b05b738e62103995470f655c4d218d6407fb`. This is not a contest submission, completed silicon design, or general-purpose protocol emulator.

## Reproduce

Install Icarus Verilog, then run `./test/run.sh` for the native pin-level checks. To also run the independent Cocotb receiver regressions, install `python -m pip install -r test/requirements.txt` and run `python test/run_cocotb.py`. Neither regression uses a PDK or replayed captures. See `test/result.txt` and `test/cocotb-result.txt` for captured results. For pin and instruction details see [docs/info.md](docs/info.md).

See [architecture and runnable host examples](docs/architecture.md) and the [competition checklist](docs/contest-checklist.md), and the [verification and AI disclosure](docs/verification.md).

The same RTL instance was reset and reloaded for UART TX 8N1 (0xA6), SPI mode 0 TX (0x96; the receiver captured all eight edges while CS held across a safe SCLK-low pause), then I²C 7-bit write (address 0x50, data 0xA6, both ACKed). Additional open-drain I²C tests covered separate data and address NACKs. The I²C receiver verifies actual bus bits and ninth-clock ACK slots; the sequencer captures ACK via SAMPLE, and the synchronous host reads it. The host supplies deterministic program segments; v0 is not an autonomous adaptive controller and does not implement I²C read, clock stretching, arbitration, or conditional branching.

The inherited 20 ns clock constraint, 8x4 tile setting, and 50 MHz metadata are **targets**, not measured clock/area estimates. RTL simulation is not synthesis, placement, routing, timing closure, DRC, LVS, or a silicon demonstration.

This is an independent prototype and is not endorsed by Jane Street or Tiny Tapeout. The official Tiny Tapeout [CMOS5L GDS and precheck run](https://github.com/Chorispora/tt-ihp-protocol-sequencer/actions/runs/51132807632) passed both jobs on release commit `83afc7f8a89141e5a965bc14d09f21d2d33c2be9`. See the [precheck log](https://github.com/Chorispora/tt-ihp-protocol-sequencer/actions/runs/51132807632/job/157942281968) and [report artifact](https://github.com/Chorispora/tt-ihp-protocol-sequencer/actions/runs/51132807632/artifacts/17586042612). Separately, the local gate-level regression on the `02935ac` design snapshot passed 5/5 Cocotb tests using `make -B GATES=yes`. These are pre-silicon checks, not fabrication, testing on silicon, or a contest submission.
