"""Host-side firmware examples. Run: python -m host.examples --help."""
import argparse
import json
from pathlib import Path
from .sequencer import assemble, byte, command, load_bytes, segment, word

def uart_tx(values, clocks_per_bit):
    if not 2 <= clocks_per_bit <= 255:
        raise ValueError("UART clocks per bit must be 2–255")
    for value in values:
        value = byte(value)
        frame = [0, *((value >> n) & 1 for n in range(8)), 1]
        yield segment((word("OUT", 1), word("DIR", 1), word("SET_TICK", clocks_per_bit),
                       *(word("OUT_TICK", bit) for bit in frame)), label=f"uart:{value:02x}")

def spi_start():
    return segment((word("OUT", 1), word("DIR", 7), word("OUT", 0)), label="spi:select")

def spi_bits(values):
    for value in values:
        for shift in range(7, -1, -1):
            mosi = ((byte(value) >> shift) & 1) << 2
            yield segment((word("OUT", mosi), word("WAIT", 1),
                           word("OUT", mosi | 2), word("WAIT", 3), word("SAMPLE"),
                           word("OUT", mosi), word("WAIT", 1)), sample=True,
                          label=f"spi:{value:02x}:bit{shift}")

def spi_end():
    return segment((word("OUT", 1),), label="spi:deselect")

async def run_spi(loader, values):
    received = []
    value, bits = 0, 0
    await loader.execute(spi_start())
    try:
        for program in spi_bits(values):
            sampled = await loader.execute(program)
            value, bits = ((value << 1) | ((sampled >> 3) & 1)), bits + 1
            if bits == 8:
                received.append(value)
                value, bits = 0, 0
    finally:
        await loader.execute(spi_end())
    return received

def i2c_start():
    return segment((word("OUT", 0), word("DIR", 0), word("DIR", 1)), label="i2c:start")

def i2c_byte(value, prev):
    """Open-drain MSB-first write; prev is the current SDA drive-low flag."""
    value = byte(value)
    for first in (7, 3):
        body = []
        for j in range(first, first-4, -1):
            cur = int(not ((value >> j) & 1))
            body += [word("DIR", 2 | prev), word("DIR", 2 | cur), word("DIR", cur)]
            prev = cur
        yield segment(body, label=f"i2c:{value:02x}:nibble{first//4}")
    yield segment((word("DIR", 2 | prev), word("DIR", 2), word("WAIT", 2),
                   word("DIR", 0), word("WAIT", 3), word("SAMPLE"), word("DIR", 2)),
                  sample=True, label=f"i2c:{value:02x}:read-ack")

def i2c_stop():
    return segment((word("DIR", 3), word("DIR", 1), word("DIR", 0)), label="i2c:stop")

async def run_i2c_write(loader, address, values):
    if not 0 <= address < 128:
        raise ValueError("I2C address must be a 7-bit unsigned value")
    await loader.execute(i2c_start())
    acks = []
    try:
        for value in (address << 1, *values):
            result = None
            for program in i2c_byte(value, 1 if not acks else 0):
                result = await loader.execute(program)
            acks.append((result & 1) == 0)
            if not acks[-1]:
                break
    finally:
        await loader.execute(i2c_stop())
    return acks

def as_object(program):
    return {"label": program.label, "sample_after_halt": program.read_sample,
            "words_hex": [f"{i:03x}" for i in program.words],
            "ui_load_hex": [f"{i:02x}" for i in load_bytes(program)],
            "ui_run_hex": [f"{command(4, program.address):02x}", "00"]}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="op", required=True)
    sub.add_parser("assemble").add_argument("file", type=Path)
    sub.add_parser("spi").add_argument("bytes", nargs="+", type=lambda s:int(s,0))
    i2c = sub.add_parser("i2c")
    i2c.add_argument("address", type=lambda s:int(s,0))
    i2c.add_argument("bytes", nargs="*", type=lambda s:int(s,0))
    uart = sub.add_parser("uart")
    uart.add_argument("bytes", nargs="+", type=lambda s:int(s,0))
    uart.add_argument("--ticks", type=int, default=4)
    args = parser.parse_args()
    if args.op == "assemble":
        plan = [segment(assemble(args.file.read_text()), append_halt=False, label="assembled")]
    elif args.op == "uart":
        plan = uart_tx(args.bytes, args.ticks)
    elif args.op == "spi":
        plan = (spi_start(), *spi_bits(args.bytes), spi_end())
    elif args.op == "i2c":
        if not 0 <= args.address < 128:
            parser.error("I2C address must be 0–127")
        def i2c_plan():
            yield i2c_start()
            for i, value in enumerate((args.address << 1, *args.bytes)):
                yield from i2c_byte(value, int(i == 0))
            yield i2c_stop()
        plan = i2c_plan()
    print(json.dumps([as_object(program) for program in plan], indent=2))

if __name__ == "__main__":
    main()
