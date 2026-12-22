"""Assembler and asynchronous pin loader for the RTL v0 protocol sequencer."""
from dataclasses import dataclass
from typing import Awaitable, Callable, Iterable

OPS = {name: code for code, name in enumerate(
    ("HALT", "OUT", "WAIT", "SAMPLE", "DIR", "OUT_TICK", "SET_TICK")
)}
NO_OPERAND = {"HALT", "SAMPLE"}

def byte(value: int) -> int:
    if not 0 <= value <= 255:
        raise ValueError(f"expected an 8-bit unsigned value, got {value}")
    return value

def word(op: str, operand: int = 0) -> int:
    op = op.upper()
    if op not in OPS:
        raise ValueError(f"unknown opcode {op!r}")
    if op in NO_OPERAND and operand:
        raise ValueError(f"{op} does not accept an operand")
    return (OPS[op] << 8) | byte(operand)

def assemble(text: str) -> tuple[int, ...]:
    """Assemble one straight-line section; decimal and Python-style hex are allowed."""
    program = []
    for line_no, raw in enumerate(text.splitlines(), 1):
        row = raw.split("#", 1)[0].split()
        if not row:
            continue
        try:
            mnemonic = row[0].upper()
            argc = 1 if mnemonic in NO_OPERAND else 2
            if len(row) != argc:
                raise ValueError("unexpected operand count")
            program.append(word(mnemonic, int(row[1], 0) if argc == 2 else 0))
        except ValueError as exc:
            raise ValueError(f"line {line_no}: {exc}") from exc
    return segment(program, append_halt=False).words

@dataclass(frozen=True)
class Segment:
    words: tuple[int, ...]
    read_sample: bool = False
    label: str = ""
    address: int = 0

def segment(words: Iterable[int], *, append_halt=True, sample=False,
            label="", address=0) -> Segment:
    out = tuple(words)
    if append_halt:
        out = (*out, word("HALT"))
    if not 0 <= address < 16 or not 0 < len(out) <= 16-address:
        raise ValueError("segment exceeds the 16-word program memory")
    if out[-1] != word("HALT") or any(not 0 <= w <= 0xFFF for w in out):
        raise ValueError("segment must end with HALT and contain only 12-bit words")
    return Segment(out, sample, label, address)

def command(op: int, data: int = 0) -> int:
    if not 0 <= op < 8 or not 0 <= data < 16:
        raise ValueError("command or nibble out of range")
    return 0x80 | (op << 4) | data

def load_bytes(program: Segment) -> tuple[int, ...]:
    """Generate one rising-edge input byte for each strobe and its low cycle."""
    ops = [(0, program.address)]
    for value in program.words:
        ops.extend(((1, value & 15), (2, (value >> 4) & 15), (3, value >> 8)))
    return tuple(value for op, data in ops for value in (command(op, data), 0))

class Loader:
    """Adapter: cycle(input_byte) drives ui_in and returns uo_out after the next edge."""

    def __init__(self, cycle: Callable[[int], Awaitable[int]]):
        self.cycle = cycle

    async def send(self, op, value=0):
        active = await self.cycle(command(op, value))
        released = await self.cycle(0)
        if not active & 0x80 or released & 0x80:
            raise RuntimeError(f"unexpected ACKs for command {op}, status {active:02x}/{released:02x}")
        return released

    async def execute(self, program: Segment, timeout=8192):
        await self.send(0, program.address)
        for val in program.words:
            await self.send(1, val & 15)
            await self.send(2, (val >> 4) & 15)
            await self.send(3, val >> 8)
        status = await self.send(4, program.address)
        for _ in range(timeout):
            if not status & 0x40:
                if status & 0x10 or not status & 0x20:
                    raise RuntimeError(f"sequencer stopped with status 0x{status:02x}")
                if program.read_sample:
                    lo = (await self.send(5)) & 15
                    hi = (await self.send(6)) & 15
                    return (hi << 4) | lo
                return None
            status = await self.cycle(0)
        raise TimeoutError("sequencer did not halt")
