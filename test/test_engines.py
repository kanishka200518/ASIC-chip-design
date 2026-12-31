"""Tests for the two engines, the receive FIFOs and the link between them."""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge

from test import start, give

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from asm import assemble  # noqa: E402

HERE = os.path.dirname(__file__)
BIT = 521


def program(name):
    with open(os.path.join(HERE, "..", "programs", name)) as f:
        return assemble(f.read())


def both(a, b):
    a = program(a)
    return a + [0x8000] * (32 - len(a)) + program(b)


async def cycles(dut, n):
    await ClockCycles(dut.clk, n)
    await FallingEdge(dut.clk)


async def send_uart(dut, byte, drive):
    for level in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
        drive(level)
        await cycles(dut, BIT)


async def read_fifo(dut, mode):
    """Read one byte bit by bit on uo[6], leaving the protocol outputs alone."""
    value = 0
    for i in range(8):
        value |= (int(dut.uo_out.value) >> 6 & 1) << i
        dut.uio_in.value = mode | 1
        await cycles(dut, 3)
        dut.uio_in.value = mode
        await cycles(dut, 3)
    return value


@cocotb.test()
async def test_fifo_order_and_overrun(dut):
    """Five bytes into a 4-byte FIFO: four kept in order, overrun flagged."""
    await start(dut, program("bridge_uart_rx.asm"), 0)
    dut.ui_in.value = 1
    dut.uio_in.value = 0b10
    await cycles(dut, 600)
    sent = [0x11, 0xA5, 0x00, 0xFF, 0x3C]
    for n, byte in enumerate(sent):
        await send_uart(dut, byte, lambda v: setattr(dut.ui_in, "value", v))
        assert int(dut.uo_out.value) >> 7 == (n == 4), f"overrun after byte {n}"
    for byte in sent[:4]:
        assert int(dut.uo_out.value) & 0x20, "rx_valid"
        got = await read_fifo(dut, 0b10)
        assert got == byte, (hex(got), hex(byte))
    assert not int(dut.uo_out.value) & 0x60


@cocotb.test()
async def test_uart_full_duplex(dut):
    """Receive one byte while sending another."""
    await start(dut, both("duplex_rx.asm", "duplex_tx.asm"), 0x4B)
    mode = 0x40 | 0b10                    # open-drain inputs, run

    def line(level):                      # receive line is uio[4]
        dut.uio_in.value = mode | level << 4 | 0x20

    line(1)
    frame = []

    async def monitor():
        while int(dut.uo_out.value) & 4 == 0:     # wait for idle
            await FallingEdge(dut.clk)
        while int(dut.uo_out.value) & 4:          # wait for start bit
            await FallingEdge(dut.clk)
        await cycles(dut, BIT // 2)
        for _ in range(10):
            frame.append(int(dut.uo_out.value) >> 2 & 1)
            await cycles(dut, BIT)

    task = cocotb.start_soon(monitor())
    await cycles(dut, 600)
    await send_uart(dut, 0xA5, line)
    await task
    assert frame == [0] + [(0x4B >> i) & 1 for i in range(8)] + [1], frame
    assert int(dut.uo_out.value) & 0x20
    dut.uio_in.value = mode | 0x30 | 0b100        # parallel view
    await cycles(dut, 1)
    assert int(dut.uo_out.value) == 0xA5


@cocotb.test()
async def test_uart_to_spi_bridge(dut):
    """Bytes arrive by UART and leave by SPI with no host involved."""
    await start(dut, both("bridge_uart_rx.asm", "bridge_spi_tx.asm"), 0)
    dut.ui_in.value = 1
    dut.uio_in.value = 0b10
    bits = []

    async def spi_device():
        last = 0
        while True:
            await FallingEdge(dut.clk)
            uo = int(dut.uo_out.value)
            if uo & 2 and not last and not uo & 4:
                bits.append(uo & 1)
            last = uo & 2

    task = cocotb.start_soon(spi_device())
    await cycles(dut, 600)
    for byte in (0x4B, 0xC3):
        await send_uart(dut, byte, lambda v: setattr(dut.ui_in, "value", v))
    await cycles(dut, 600)
    task.cancel()
    got = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    assert got == [0x4B, 0xC3], [hex(x) for x in got]


@cocotb.test()
async def test_i2c_clock_stretching(dut):
    """A slow device holds SCL low; the data must still arrive intact."""
    await start(dut, program("i2c_write_stretch.asm"), 0xA6)
    seen, last_scl, last_low, hold, stretched = [], 1, 0, 0, 0
    for _ in range(40000):
        oe = int(dut.uio_oe.value)
        sda = 0 if oe & 0x10 or len(seen) == 8 else 1     # device ACKs
        if last_low and not oe & 0x20 and stretched < 9:   # master let go
            hold, stretched = 2000, stretched + 1
        scl = 0 if oe & 0x20 or hold else 1
        hold = max(hold - 1, 0)
        if scl and not last_scl and len(seen) < 9:
            seen.append(sda)
        last_scl, last_low = scl, oe >> 5 & 1
        dut.uio_in.value = 0xC0 | 0b10 | sda << 4 | scl << 5
        await FallingEdge(dut.clk)
    assert stretched == 9
    assert seen[:8] == [(0xA6 >> i) & 1 for i in range(7, -1, -1)], seen
    dut.uio_in.value = 0xC0 | 0b110
    await cycles(dut, 1)
    assert int(dut.uo_out.value) >> 7 == 0, "ACK not read"


@cocotb.test()
async def test_onewire_presence(dut):
    """Reset pulse length, then presence detected or not."""
    for present in (True, False):
        await start(dut, program("onewire_reset.asm"), 0)
        low, after = 0, None
        for _ in range(40000):
            pulled = int(dut.uio_oe.value) >> 4 & 1
            if pulled:
                low, after = low + 1, 0
            elif after is not None:
                after += 1
            # device: answers 30 us after release, for 120 us
            answer = present and after is not None and 1800 < after < 9000
            line = 0 if pulled or answer else 1
            dut.uio_in.value = 0x40 | 0b10 | line << 4 | 0x20
            await FallingEdge(dut.clk)
        assert 28800 <= low < 28900, low
        assert int(dut.uo_out.value) & 0xC == (4 if present else 8)
