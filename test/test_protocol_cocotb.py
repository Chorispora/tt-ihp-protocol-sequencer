"""Exercise external top-level pins in one Icarus/Cocotb RTL simulation."""
from pathlib import Path
import random

from host.examples import run_i2c_write, run_spi, uart_tx
from host.sequencer import Loader, assemble
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer

HALT, OUT, WAIT, SAMPLE, DIR, OUT_TICK, SET_TICK = range(7)

class Host:
    def __init__(self, dut):
        self.d = dut
        self.monitor = None

    @property
    def status(self):
        return int(self.d.uo_out.value)

    @property
    def pins(self):
        return int(self.d.uio_out.value)

    @property
    def oe(self):
        return int(self.d.uio_oe.value)

    async def tick(self):
        await RisingEdge(self.d.clk)
        await Timer(1, unit="ns")
        if self.monitor:
            self.monitor()

    async def reset(self, i2c=False):
        self.monitor = None
        await FallingEdge(self.d.clk)
        self.d.ui_in.value = 0
        self.d.ena.value = 1
        self.d.i2c_mode.value = i2c
        self.d.ext_in.value = 0
        self.d.slave_pulls_sda.value = 0
        self.d.rst_n.value = 0
        await self.tick()
        assert self.oe == 0 and self.status == 0
        await FallingEdge(self.d.clk)
        self.d.rst_n.value = 1
        await self.tick()

    async def cmd(self, op, data=0):
        assert 0 <= data <= 15
        await FallingEdge(self.d.clk)
        self.d.ui_in.value = 0x80 | (op << 4) | data
        await self.tick()
        assert self.status & 0x80, (op, data, self.status)
        await FallingEdge(self.d.clk)
        self.d.ui_in.value = 0
        await self.tick()
        assert not self.status & 0x80

    async def load(self, instructions):
        assert len(instructions) <= 16
        await self.cmd(0, 0)
        for op, data in instructions:
            await self.cmd(1, data & 0xF)
            await self.cmd(2, data >> 4)
            await self.cmd(3, op)

    async def finish(self):
        for _ in range(600):
            if not self.status & 0x40:
                assert self.status & 0x30 == 0x20, self.status
                return
            await self.tick()
        raise AssertionError("timeout")

    async def segment(self, instructions):
        await self.load([*instructions, (HALT, 0)])
        await self.cmd(4)
        await self.finish()

    async def sample_low(self):
        await self.cmd(5)
        return self.status & 0xF

async def uart(h):
    byte = 0xA6
    frame = [0] + [(byte >> bit) & 1 for bit in range(8)] + [1]
    await h.load([(OUT, 1), (DIR, 1), (SET_TICK, 4)]
                 + [(OUT_TICK, bit) for bit in frame] + [(HALT, 0)])
    await h.cmd(4)
    await h.tick()
    assert h.oe == 1 and h.pins & 1
    await h.tick()
    await h.tick()
    samples = []
    for cycle in range(40):
        assert h.oe == 1 and h.status & 0x40
        samples.append(h.pins & 1)
        if cycle != 39:
            await h.tick()
    assert samples == [bit for bit in frame for _ in range(4)]
    decoded = sum(samples[4*(i+1)+2] << i for i in range(8))
    assert decoded == byte
    await h.finish()
    assert h.pins & 1
    h.d._log.info("UART 8N1 decoded 0x%02X; 40 samples; 4 clocks/bit", decoded)

async def spi(h):
    captured, previous = [], 0
    def receiver():
        nonlocal previous
        val = h.pins
        if h.oe & 7 == 7 and val & 2 and not previous & 2:
            assert val & 1 == 0, "CS was not asserted at SCLK rising edge"
            captured.append((val >> 2) & 1)
        previous = val
    h.monitor = receiver
    byte = 0x96
    bits = [(byte >> i) & 1 for i in reversed(range(8))]
    def edges(chunk):
        return [(OUT, (bit << 2) | clock) for bit in chunk for clock in (0, 2)]
    await h.segment([(OUT, 1), (DIR, 7)] + edges(bits[:4]) + [(OUT, bits[3] << 2)])
    assert captured == bits[:4] and h.pins & 3 == 0
    await h.segment(edges(bits[4:]) + [(OUT, bits[7] << 2), (OUT, 1 | (bits[7] << 2))])
    assert captured == bits and h.pins & 3 == 1
    decoded = sum(bit << (7-i) for i, bit in enumerate(captured))
    assert decoded == byte
    h.monitor = None
    h.d._log.info("SPI mode 0 decoded 0x%02X; 8 rising edges; CS held through reload", decoded)

class I2CPeripheral:
    """Open-drain address/byte receiver. Decides ACK/NACK from the observed bus."""
    def __init__(self, host, address, data_ack):
        self.h = host
        self.address = address
        self.data_ack = data_ack
        self.prev = (1, 1)
        self.active = False
        self.bits, self.bytes, self.acks = [], [], []
        self.ack_phase = 0    # 0=data, 1=wait for falling, 2=ACK active, 3=release next falling
        self.pull_ack = False
        self.starts, self.stops = 0, 0
        self.selected = False

    def observe(self):
        # The peripheral does not inspect the microprogram or host selects.
        d = self.h.d
        scl, sda = int(d.scl.value), int(d.sda.value)
        old_scl, old_sda = self.prev
        assert self.h.pins & self.h.oe & 3 == 0, "not open drain"
        if scl and old_scl and (sda != old_sda):
            if not sda:
                self.starts += 1
                assert not self.active
                self.active = True
                self.bits = []
            else:
                self.stops += 1
                assert self.active
                self.active = False
        if self.active and scl and not old_scl:
            if self.ack_phase == 2:
                assert not self.h.oe & 1, "host held SDA low in the ACK slot"
                assert sda == (0 if self.pull_ack else 1)
                self.acks.append(sda)
                self.ack_phase = 3
            else:
                assert self.ack_phase == 0
                self.bits.append(sda)
                if len(self.bits) == 8:
                    value = sum(bit << (7-i) for i, bit in enumerate(self.bits))
                    self.bytes.append(value)
                    if len(self.bytes) == 1:
                        self.selected = value == (self.address << 1)
                        self.pull_ack = self.selected
                    else:
                        self.pull_ack = self.selected and self.data_ack
                    self.bits = []
                    self.ack_phase = 1
        if self.active and old_scl and not scl:
            if self.ack_phase == 1:
                d.slave_pulls_sda.value = int(self.pull_ack)
                self.ack_phase = 2
            elif self.ack_phase == 3:
                d.slave_pulls_sda.value = 0
                self.ack_phase = 0
        self.prev = scl, sda

async def i2c_tx(h, address, data, data_ack):
    dev = I2CPeripheral(h, address=0x50, data_ack=data_ack)
    h.monitor = dev.observe
    await h.segment([(OUT, 0), (DIR, 0), (DIR, 1)])
    prev = 1
    observed_acks = []
    for value in [address << 1] + ([] if data is None else [data]):
        for first in (7, 3):
            cmds = []
            for j in range(first, first-4, -1):
                cur = int(not ((value >> j) & 1))
                cmds.extend([(DIR, 2 | prev), (DIR, 2 | cur), (DIR, cur)])
                prev = cur
            await h.segment(cmds)
        await h.segment([(DIR, 2 | prev), (DIR, 2), (WAIT, 2), (DIR, 0),
                         (WAIT, 3), (SAMPLE, 0), (DIR, 2)])
        observed_acks.append((await h.sample_low()) & 1)
        prev = 0
    await h.segment([(DIR, 3), (DIR, 1), (DIR, 0)])
    assert dev.starts == 1 and dev.stops == 1 and not dev.active
    assert h.oe == 0 and int(h.d.scl.value) == int(h.d.sda.value) == 1
    assert dev.bytes == [address << 1] + ([] if data is None else [data])
    assert observed_acks == dev.acks
    h.monitor = None
    h.d._log.info("I2C wire bytes %s; sampled ACK bits %s; START/STOP %d/%d",
                 [f"0x{b:02X}" for b in dev.bytes], observed_acks, dev.starts, dev.stops)
    return observed_acks

async def start(d):
    d.clk.value = 0
    d.rst_n.value = 1
    d.ena.value = 0
    d.ui_in.value = 0
    d.ext_in.value = 0
    d.i2c_mode.value = 0
    d.slave_pulls_sda.value = 0
    cocotb.start_soon(Clock(d.clk, 10, unit="ns").start())
    return Host(d)

@cocotb.test()
async def same_rtl_reset_reload_switch(dut):
    h = await start(dut)
    await h.reset()
    await uart(h)
    await h.reset()
    # Prove the pre-reset UART word 0 cannot execute.
    await h.cmd(4)
    assert h.status & 0x30 == 0x10 and h.oe == 0
    await spi(h)
    await h.reset(i2c=True)
    assert await i2c_tx(h, 0x50, 0xA6, True) == [0, 0]

@cocotb.test()
async def i2c_data_nack(dut):
    h = await start(dut)
    await h.reset(i2c=True)
    dev = I2CPeripheral(h, address=0x50, data_ack=False)
    h.monitor = dev.observe
    assert await run_i2c_write(loader_for(h), 0x50, [0x73, 0xe2]) == [True, False]
    assert dev.bytes == [0xa0, 0x73] and dev.acks == [0, 1] and dev.stops == 1
    dut._log.info("Data NACK: wire bytes A0 73, ACK bits [0, 1], queued E2 not transmitted, STOP seen")

@cocotb.test()
async def i2c_address_nack(dut):
    h = await start(dut)
    await h.reset(i2c=True)
    dev = I2CPeripheral(h, address=0x50, data_ack=True)
    h.monitor = dev.observe
    assert await run_i2c_write(loader_for(h), 0x52, [0xe2]) == [False]
    assert dev.bytes == [0xa4] and dev.acks == [1] and dev.stops == 1
    dut._log.info("Address NACK: wire byte A4, ACK bit [1], queued E2 not transmitted, STOP seen")


class UartReceiver:
    def __init__(self, h, clocks_per_bit):
        self.h = h
        self.clocks = clocks_per_bit
        self.prev = 1
        self.clock_index = None
        self.frame = []
        self.decoded = []

    def observe(self):
        wire = self.h.pins & 1 if self.h.oe & 1 else 1
        if self.clock_index is None and self.prev == 1 and wire == 0:
            self.clock_index = 0
            self.frame = []
        if self.clock_index is not None:
            if self.clock_index % self.clocks == self.clocks // 2:
                self.frame.append(wire)
            self.clock_index += 1
            if self.clock_index == 10*self.clocks:
                assert self.frame[0] == 0 and self.frame[-1] == 1
                self.decoded.append(sum(self.frame[1+i] << i for i in range(8)))
                self.clock_index = None
        self.prev = wire


class SpiMode0Slave:
    def __init__(self, h, tx_reply):
        self.h = h
        self.reply = [(b >> bit) & 1 for b in tx_reply for bit in range(7,-1,-1)]
        self.mosi = []
        self.previous_cs, self.previous_clock = 1, 0
        self.selects = self.deselects = 0

    def observe(self):
        h = self.h
        cs = (h.pins & 1) if h.oe & 1 else 1
        clk = (h.pins >> 1) & 1
        assert not h.oe & 8, "master drove MISO"
        if self.previous_cs and not cs:
            self.selects += 1
            assert not clk, "selected outside idle-low clock"
            h.d.ext_in.value = self.reply[0] << 3
        if not cs:
            if clk and not self.previous_clock:
                self.mosi.append((h.pins >> 2) & 1)
            elif not clk and self.previous_clock:
                index = len(self.mosi)
                h.d.ext_in.value = (self.reply[index] << 3) if index < len(self.reply) else 0
        if cs and not self.previous_cs:
            self.deselects += 1
            assert not clk, "deselected outside idle-low clock"
            h.d.ext_in.value = 0
        self.previous_cs, self.previous_clock = cs, clk

    def decoded(self):
        assert len(self.mosi) == len(self.reply)
        return [sum(self.mosi[j+i] << (7-i) for i in range(8))
                for j in range(0, len(self.mosi), 8)]


def loader_for(h):
    async def cycle(value):
        await FallingEdge(h.d.clk)
        h.d.ui_in.value = value
        await h.tick()
        return h.status
    return Loader(cycle)


@cocotb.test()
async def seeded_multibyte_uart_and_full_duplex_spi(dut):
    h = await start(dut)
    loader = loader_for(h)
    randomizer = random.Random(20261223)
    uart_bytes = [0x00, 0xff, *[randomizer.randrange(256) for _ in range(4)]]
    tx = [0x00, 0xff, *[randomizer.randrange(256) for _ in range(3)]]
    rx = [0xff, 0x00, *[randomizer.randrange(256) for _ in range(3)]]
    ticks = randomizer.choice((3, 4, 5, 7))
    assembled_uart = assemble((Path(__file__).resolve().parents[1]/"examples"/"uart_a6.seq").read_text())
    assert assembled_uart == next(uart_tx([0xa6], 4)).words
    await h.reset()
    uart_sink = UartReceiver(h, ticks)
    h.monitor = uart_sink.observe
    for program in uart_tx(uart_bytes, ticks):
        await loader.execute(program)
    assert uart_sink.decoded == uart_bytes
    dut._log.info("Seed 20261223 UART receiver: %s, clock divisor %d",
                  bytes(uart_sink.decoded).hex(" "), ticks)

    await h.reset()
    rx_tx = SpiMode0Slave(h, rx)
    h.monitor = rx_tx.observe
    received = await run_spi(loader, tx)
    assert rx_tx.decoded() == tx and received == rx
    assert rx_tx.selects == 1 and rx_tx.deselects == 1
    dut._log.info("Seed 20261223 SPI MOSI decoded: %s; slave MISO sampled: %s; %d edges, one CS interval",
                  bytes(rx_tx.decoded()).hex(" "), bytes(received).hex(" "), len(rx_tx.mosi))

    await h.reset(i2c=True)
    dev = I2CPeripheral(h, address=0x50, data_ack=True)
    h.monitor = dev.observe
    i2c_bytes = [0, 255, *[randomizer.randrange(256) for _ in range(3)]]
    acks = await run_i2c_write(loader, 0x50, i2c_bytes)
    assert acks == [True] * 6 and dev.acks == [0]*6
    assert dev.bytes == [0xa0, *i2c_bytes] and (dev.starts, dev.stops) == (1,1)
    dut._log.info("Seed 20261223 I2C wire bytes: %s; ACK bits %s; START/STOP 1/1",
                  bytes(dev.bytes).hex(" "), dev.acks)


@cocotb.test()
async def illegal_opcode_fault_and_clean_protocol_reload(dut):
    h = await start(dut)
    await h.reset()
    await h.load([(OUT, 1), (DIR, 1), (0xf, 0), (OUT, 0), (HALT, 0)])
    await h.cmd(4)
    assert h.pins == 1 and h.oe == 0 and h.status & 0x40
    await h.tick()
    assert h.oe == 1 and h.status & 0x40
    await h.tick()
    assert h.status & 0x70 == 0x10 and h.oe == 0
    for _ in range(4):
        await h.tick()
        assert h.pins == 1 and h.status & 0x70 == 0x10, "executed instruction after fault"
    await h.reset()
    await h.cmd(4, 2)
    assert h.status & 0x70 == 0x10 and h.oe == 0, "old program survived reset"
    await h.reset()
    assert await h.sample_low() == 0
    await uart(h)
    dut._log.info("Illegal opcode: released OE, blocked fall-through, reset rejected stale word, clean UART reload")
