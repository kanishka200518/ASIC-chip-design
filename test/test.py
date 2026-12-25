import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge


async def load(dut, word):
    for byte in (word & 0xFF, word >> 8):
        dut.ui_in.value = byte
        dut.uio_in.value = 1
        await ClockCycles(dut.clk, 4)
        await FallingEdge(dut.clk)
        dut.uio_in.value = 0
        await ClockCycles(dut.clk, 4)
        await FallingEdge(dut.clk)


@cocotb.test()
async def test_project(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1

    await load(dut, 0x0804)  # SET 1, wait 4
    await load(dut, 0x0002)  # SET 0, wait 2
    await load(dut, 0x8000)  # JMP 0

    dut.uio_in.value = 2  # run
    for _ in range(20):
        await FallingEdge(dut.clk)
        if int(dut.uo_out.value) == 1:
            break

    seen = []
    for _ in range(27):
        seen.append(int(dut.uo_out.value))
        await FallingEdge(dut.clk)

    # exact timing: 5 cycles high, 4 cycles low, repeated
    assert seen == ([1] * 5 + [0] * 4) * 3, seen


@cocotb.test()
async def test_uart_tx(dut):
    """Send the letter K as UART 8N1, using only a program (no new hardware)."""
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1

    bit_cycles = 521  # about 115200 baud with a 60 MHz clock
    char = ord("K")
    data = [(char >> i) & 1 for i in range(8)]  # least significant bit first
    levels = [1, 0] + data + [1]  # idle, start, data, stop

    for level in levels:
        await load(dut, (level << 11) | (bit_cycles - 1))  # SET
    await load(dut, 0x8000)  # JMP 0

    dut.uio_in.value = 2  # run

    # wait for the idle level, then for the start bit
    for wanted in (1, 0):
        for _ in range(2 * bit_cycles):
            await FallingEdge(dut.clk)
            if int(dut.uo_out.value) & 1 == wanted:
                break
        else:
            assert False, f"output never became {wanted}"

    await ClockCycles(dut.clk, bit_cycles // 2)  # middle of the start bit
    await FallingEdge(dut.clk)
    frame = []
    for _ in range(10):
        frame.append(int(dut.uo_out.value) & 1)
        await ClockCycles(dut.clk, bit_cycles)
        await FallingEdge(dut.clk)

    assert frame == [0] + data + [1], frame


@cocotb.test()
async def test_uart_rx(dut):
    """Receive the letter K as UART 8N1, again using only a program."""
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1

    bit_cycles = 521
    program = [
        0xA000 | (1 << 12),  # WAIT for ui[0] high (idle)
        0xA000,              # WAIT for ui[0] low (start bit)
        779,                 # SET: delay to the middle of data bit 0
    ]
    program += [0xC000 | ((bit_cycles - 1) << 3)] * 8  # IN ui[0], 8 times
    program += [0x8000]      # JMP 0
    for word in program:
        await load(dut, word)

    dut.ui_in.value = 1      # idle line
    dut.uio_in.value = 0b110  # run, and show the received byte
    await ClockCycles(dut.clk, bit_cycles)
    await FallingEdge(dut.clk)

    for char in (ord("K"), 0xA5):
        frame = [0] + [(char >> i) & 1 for i in range(8)] + [1]
        for level in frame:
            dut.ui_in.value = level
            await ClockCycles(dut.clk, bit_cycles)
            await FallingEdge(dut.clk)
        assert int(dut.uo_out.value) == char, hex(int(dut.uo_out.value))


@cocotb.test()
async def test_uart_rx_tolerance(dut):
    """Receive back-to-back bytes from a sender about 3% fast or slow."""
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0

    program = [0xB000, 0xA000, 779] + [0xC000 | (520 << 3)] * 8 + [0x8000]

    for sender_bit in (505, 537):  # our receiver expects 521
        dut.uio_in.value = 0
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 5)
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        for word in program:
            await load(dut, word)

        dut.ui_in.value = 1
        dut.uio_in.value = 0b110
        await ClockCycles(dut.clk, 600)
        await FallingEdge(dut.clk)

        for char in (0x00, 0xFF, 0x55, 0xAA, ord("K")):
            frame = [0] + [(char >> i) & 1 for i in range(8)] + [1]
            for level in frame:
                dut.ui_in.value = level
                await ClockCycles(dut.clk, sender_bit)
                await FallingEdge(dut.clk)
            got = int(dut.uo_out.value)
            assert got == char, f"bit={sender_bit} sent={char:#x} got={got:#x}"


async def start(dut, program, tx):
    """Reset, load a program and a transmit byte (the chip is left stopped)."""
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    for word in program:
        await load(dut, word)
    await load_tx(dut, tx)


async def load_tx(dut, byte):
    dut.uio_in.value = 0
    await ClockCycles(dut.clk, 4)
    await FallingEdge(dut.clk)
    dut.ui_in.value = byte
    dut.uio_in.value = 0b1001  # load tx + strobe
    await ClockCycles(dut.clk, 4)
    await FallingEdge(dut.clk)
    dut.uio_in.value = 0b1000
    await ClockCycles(dut.clk, 4)
    await FallingEdge(dut.clk)
    dut.uio_in.value = 0


# programs/uart_tx_any.asm
UART_ANY = [0x0A08, 0x0208, 0xE207, 0x9702, 0x0A08, 0x8000]
# programs/spi_tx.asm
SPI_TX = [0x2004, 0x8C04, 0xF002, 0x8B03, 0x8A00, 0x9702, 0x8D00, 0x8007]


@cocotb.test()
async def test_uart_any_byte(dut):
    """One program sends different bytes without being reloaded."""
    await start(dut, UART_ANY, 0x4B)
    for char in (0x4B, 0xA7):
        await load_tx(dut, char)
        dut.uio_in.value = 0b10  # run
        for wanted in (1, 0):
            for _ in range(1100):
                await FallingEdge(dut.clk)
                if int(dut.uo_out.value) & 1 == wanted:
                    break
            else:
                assert False, f"output never became {wanted}"
        await ClockCycles(dut.clk, 260)
        await FallingEdge(dut.clk)
        frame = []
        for _ in range(10):
            frame.append(int(dut.uo_out.value) & 1)
            await ClockCycles(dut.clk, 521)
            await FallingEdge(dut.clk)
        assert frame == [0] + [(char >> i) & 1 for i in range(8)] + [1], frame


@cocotb.test()
async def test_spi_tx(dut):
    """Sample MOSI on each rising clock edge while chip select is low."""
    await start(dut, SPI_TX, 0)
    for char in (0x4B, 0xA7, 0x01):
        await load_tx(dut, char)
        dut.uio_in.value = 0b10  # run
        bits, last_sck = [], 0
        for _ in range(150):
            await FallingEdge(dut.clk)
            out = int(dut.uo_out.value)
            sck = (out >> 1) & 1
            if sck and not last_sck:
                assert not out & 4, "clock pulsed while not selected"
                bits.append(out & 1)
            last_sck = sck
        assert bits == [(char >> i) & 1 for i in range(7, -1, -1)], bits
        assert int(dut.uo_out.value) & 4, "chip select not released"
