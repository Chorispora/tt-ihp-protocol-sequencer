# Jane Street protocol emulator ASIC: submission checklist

Primary source: [contest rules and FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/).
The organizer lists the deadline as 18 January 2027, 23:59 AoE, which is
19 January 2027, 19:59 Beijing time. One entry per team; solo and team entries
are both allowed. The sign-up form is for updates and is not the submission.

| Item | This checkout | What is needed for submission |
|---|---|---|
| Open-source public repository link | [Public release `83afc7f`](https://github.com/Chorispora/tt-ihp-protocol-sequencer/tree/83afc7f8a89141e5a965bc14d09f21d2d33c2be9) includes the RTL, license, tests and reproduction instructions | Use the public repository link in the final form |
| Standard template and footprint | Official IHP Verilog template baseline `3b87b05b738e62103995470f655c4d218d6407fb`; `8x4` release footprint | Competition instructions specify IHP 130 nm CMOS5L, and recommend setting the competition `info.yaml` to `8x4`; smaller designs are allowed. Check the selected configuration before final hardening |
| GDS and precheck | [Official CMOS5L run](https://github.com/Chorispora/tt-ihp-protocol-sequencer/actions/runs/51132807632) passed GDS and precheck on release commit `83afc7f`; [precheck log](https://github.com/Chorispora/tt-ihp-protocol-sequencer/actions/runs/51132807632/job/157942281968) and [report artifact](https://github.com/Chorispora/tt-ihp-protocol-sequencer/actions/runs/51132807632/artifacts/17586042612) | Keep evidence tied to the verified revision; rerun after RTL, pinout or physical configuration changes |
| Gate-level simulation | Separate local run on design snapshot `02935ac`: `make -B GATES=yes`, 5/5 Cocotb tests passed | Keep the local netlist result distinct from the official precheck; rerun after design changes |
| Architecture and machine format | [Architecture](architecture.md) and [ISA/pins](info.md) included | Keep in sync with any change; disclose limitations and design tradeoffs |
| Assembler and example software | Assembler + synchronous host adapter and UART/SPI/I²C examples, exercised on RTL | Validate final release scripts; document board adapter and hardware hookups if demonstrated |
| Verification write-up | Native and Cocotb sources and logs included | Publish final commands, seeds, independently decoded outcomes, negative tests and known gaps |
| AI use disclosure | AI-assisted prototype implementation, test construction, documentation and validation | Describe actual use and human review in final write-up, per organizer |
| Optional video/demo | No hardware demonstration claimed | Optional; if included, distinguish RTL simulation from a board demonstration |
| Final submission | Not performed | Verify the organizer's final submission link and submit the public repository to the official form after owner approval |

The organizing criterion is flexibility, not the number of hardcoded peripheral
blocks. This sequencer can load new programs but relies on the host for
branching and package-sized segments; protocol breadth and autonomous
behavior should not be overstated.
