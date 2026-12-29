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


# programs/spi_duplex.asm
SPI_DUPLEX = [0x2004, 0x8C04, 0xF002, 0x8B00, 0xC010, 0x8A00, 0x9702, 0x8D00, 0x8008]
# programs/i2c_write.asm
I2C_WRITE = [0x192C, 0x88FF, 0x8A96, 0xF0DC, 0x8BFF, 0x8A96, 0x9703, 0x8996, 0x8B96, 0xC4B0, 0x8A96, 0x8896, 0x8BFF, 0x8900, 0x800E]


@cocotb.test()
async def test_spi_duplex(dut):
    """Send and receive a byte at the same time, MSB first."""
    await start(dut, SPI_DUPLEX, 0)
    for sent, reply in ((0x4B, 0xC2), (0xA7, 0x01), (0x01, 0x80)):
        await load_tx(dut, sent)
        dut.ui_in.value = 0
        dut.uio_in.value = 0b10000010  # msb first + run
        got, to_send, last_sck, last_cs = [], [], 0, 1
        for _ in range(200):
            await FallingEdge(dut.clk)
            out = int(dut.uo_out.value)
            sck, cs = (out >> 1) & 1, (out >> 2) & 1
            if last_cs and not cs:  # selected: device puts out its first bit
                to_send = [(reply >> i) & 1 for i in range(7, -1, -1)]
                dut.ui_in.value = to_send.pop(0)
            if sck and not last_sck:
                got.append(out & 1)
            if last_sck and not sck and to_send:
                dut.ui_in.value = to_send.pop(0)
            last_sck, last_cs = sck, cs
        assert got == [(sent >> i) & 1 for i in range(7, -1, -1)], got
        dut.uio_in.value = 0b10000110  # show received byte
        await FallingEdge(dut.clk)
        assert int(dut.uo_out.value) == reply, hex(int(dut.uo_out.value))


@cocotb.test()
async def test_i2c_write(dut):
    """A model I2C device receives a byte and answers (or stays silent)."""
    await start(dut, I2C_WRITE, 0)
    for byte, answer in ((0xA0, True), (0x52, False)):
        await load_tx(dut, byte)
        mode = 0b01000010  # open-drain mode + run
        dut.uio_in.value = mode | 0b00110000
        bits, device_low, last_scl, last_sda = [], False, 1, 1
        started = stopped = False
        for _ in range(9000):
            await FallingEdge(dut.clk)
            oe = int(dut.uio_oe.value)
            assert oe & 0b11001111 == 0 and int(dut.uio_out.value) == 0
            sda = 0 if (oe & 0x10) or device_low else 1
            scl = 0 if oe & 0x20 else 1
            if scl and last_scl and last_sda and not sda:
                started = True
            if scl and last_scl and sda and not last_sda:
                stopped = True
            if started and scl and not last_scl and len(bits) < 8:
                bits.append(sda)
            if last_scl and not scl and len(bits) == 8:
                device_low = answer and not device_low  # ACK for one clock
                if not device_low:
                    bits.append(None)
                elif not answer:
                    bits.append(None)
            last_scl, last_sda = scl, sda
            dut.uio_in.value = mode | (sda << 4) | (scl << 5)
        assert started and stopped
        assert bits[:8] == [(byte >> i) & 1 for i in range(7, -1, -1)], bits
        dut.uio_in.value = mode | 0b00110100  # show received byte
        await FallingEdge(dut.clk)
        ack_bit = int(dut.uo_out.value) >> 7
        assert ack_bit == (0 if answer else 1), ack_bit


# programs/uart_stream.asm
UART_STREAM = [0x0A08, 0x8400, 0x0208, 0xE207, 0x9703, 0x0A08, 0x8001]
# programs/i2c_reg_write.asm
I2C_REG = [0x88FF, 0x8A96, 0x8400, 0xF0DC, 0x8BFF, 0x8A96, 0x9703, 0x8996, 0x8B96, 0xC4B0, 0x8A96, 0x9222, 0x8896, 0x8BFF, 0x8900, 0x800F]


async def give(dut, byte, mode):
    """Hand one byte to a running program."""
    dut.ui_in.value = byte
    dut.uio_in.value = mode | 0b1001
    await ClockCycles(dut.clk, 4)
    await FallingEdge(dut.clk)
    dut.uio_in.value = mode | 0b1000
    await ClockCycles(dut.clk, 2)
    await FallingEdge(dut.clk)
    dut.uio_in.value = mode


@cocotb.test()
async def test_uart_stream(dut):
    """Several bytes, with the program waiting for each one."""
    await start(dut, UART_STREAM, 0x4B)
    dut.uio_in.value = 0b10
    for index, char in enumerate((0x4B, 0x00, 0xA7)):
        if index:
            for _ in range(3000):
                await FallingEdge(dut.clk)
                if int(dut.uo_out.value) & 0x10:
                    break
            else:
                assert False, "never asked for the next byte"
            assert int(dut.uo_out.value) & 1, "line must idle high while waiting"
            await give(dut, char, 0b10)
        # after give() the start bit is already under way, so only look for low
        for wanted in ((0,) if index else (1, 0)):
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
            if len(frame) < 10:
                await ClockCycles(dut.clk, 521)
                await FallingEdge(dut.clk)
        assert frame == [0] + [(char >> i) & 1 for i in range(8)] + [1], frame


@cocotb.test()
async def test_i2c_register_write(dut):
    """Three bytes in one I2C transaction, each acknowledged or not."""
    for answers in ([True, True, True], [True, False, True]):
        send = [0xA0, 0x10, 0x5C]
        await start(dut, I2C_REG, send[0])
        mode = 0b01000010
        sda = scl = 1
        dut.uio_in.value = mode | 0b00110000
        got, bits, clocks, device_low = [], [], 0, False
        next_byte, starts, stops = 1, 0, 0
        for _ in range(30000):
            await FallingEdge(dut.clk)
            oe = int(dut.uio_oe.value)
            last_sda, last_scl = sda, scl
            sda = 0 if (oe & 0x10) or device_low else 1
            scl = 0 if oe & 0x20 else 1
            if scl and last_scl and last_sda and not sda:
                starts += 1
            if scl and last_scl and sda and not last_sda:
                stops += 1
            if scl and not last_scl and starts and len(got) < 3:
                if clocks < 8:
                    bits.append(sda)
                clocks += 1
            if last_scl and not scl:
                if clocks == 8:
                    device_low = answers[len(got)]
                elif clocks == 9:
                    device_low = False
                    got.append(int("".join(map(str, bits)), 2))
                    bits, clocks = [], 0
            dut.uio_in.value = mode | (sda << 4) | (scl << 5)
            if int(dut.uo_out.value) & 0x10 and next_byte < 3:
                await give(dut, send[next_byte], mode | (sda << 4) | (scl << 5))
                next_byte += 1
        assert got == send, got
        assert (starts, stops) == (1, 1), (starts, stops)
        dut.uio_in.value = mode | 0b00110100
        await FallingEdge(dut.clk)
        rx = int(dut.uo_out.value)
        acks = [(rx >> i) & 1 for i in (5, 6, 7)]
        assert acks == [0 if a else 1 for a in answers], acks


# programs/i2c_read.asm (needs more than 16 instructions)
I2C_READ = [0x88FF, 0x8A96, 0xF0DC, 0x8BFF, 0x8A96, 0x9702, 0x8996, 0x8B96, 0xC4B0, 0x8A96, 0x8996, 0x8B96, 0xC4B0, 0x8A96, 0x970A, 0x8996, 0x8BFF, 0x8A96, 0x8896, 0x8BFF, 0x8900, 0x8015]


@cocotb.test()
async def test_i2c_read(dut):
    """A model I2C device is addressed and returns one byte."""
    for data in (0x3C, 0xC9):
        await start(dut, I2C_READ, 0xA1)
        mode = 0b11000010  # msb first + open drain + run
        sda = scl = 1
        dut.uio_in.value = mode | 0b00110000
        bits, falls, rises, device_low = [], 0, 0, False
        starts, stops, master_ack = 0, 0, None
        for _ in range(16000):
            await FallingEdge(dut.clk)
            oe = int(dut.uio_oe.value)
            last_sda, last_scl = sda, scl
            sda = 0 if (oe & 0x10) or device_low else 1
            scl = 0 if oe & 0x20 else 1
            if scl and last_scl and last_sda and not sda:
                starts += 1
            if scl and last_scl and sda and not last_sda:
                stops += 1
            if starts and scl and not last_scl:
                rises += 1
                if rises <= 8:
                    bits.append(sda)
                if rises == 18:
                    master_ack = sda
            if starts and last_scl and not scl:
                falls += 1  # the first fall is the end of START
                if falls == 9:
                    device_low = True  # acknowledge the address
                elif 10 <= falls <= 17:
                    device_low = not (data >> (17 - falls)) & 1
                else:
                    device_low = False
            dut.uio_in.value = mode | (sda << 4) | (scl << 5)
        assert int("".join(map(str, bits)), 2) == 0xA1, bits
        assert (starts, stops, master_ack) == (1, 1, 1), (starts, stops, master_ack)
        dut.uio_in.value = mode | 0b00110100
        await FallingEdge(dut.clk)
        assert int(dut.uo_out.value) == data, hex(int(dut.uo_out.value))


# programs/ws2812.asm
WS2812 = [0x8400, 0x8917, 0xF017, 0x8819, 0x9701, 0x8000]
# programs/dmx512.asm
DMX512 = [0x07FF, 0x07FF, 0x07FF, 0x0ACF, 0x8400, 0x00EF, 0xE0EE, 0x9706, 0x09DF, 0x9324, 0x8000]
# programs/ps2_rx.asm
PS2_RX = [0xB000, 0xA000, 0xB000, 0xA000, 0xC001, 0xB000, 0x9703, 0xA000, 0xB000, 0xA000, 0xB000, 0x8000]


async def record(dut, trace):
    """Note uo[0] on every cycle, even while a byte is being handed over."""
    while True:
        await FallingEdge(dut.clk)
        trace.append(int(dut.uo_out.value) & 1)


@cocotb.test()
async def test_ws2812(dut):
    """One LED colour: check every pulse width."""
    colour = [0x12, 0xF0, 0x81]
    await start(dut, WS2812, colour[0])
    trace, feed = [], colour[1:]
    dut.uio_in.value = 0b10
    cocotb.start_soon(record(dut, trace))
    for _ in range(2400):
        await FallingEdge(dut.clk)
        if int(dut.uo_out.value) & 0x10 and feed:
            await give(dut, feed.pop(0), 0b10)
    highs = [len(run) for run in "".join(map(str, trace)).split("0") if run]
    want = [48 if byte >> i & 1 else 24 for byte in colour for i in range(7, -1, -1)]
    assert highs == want, highs


@cocotb.test()
async def test_dmx512(dut):
    """Break, mark, then four slots at 240 cycles per bit."""
    slots = [0x00, 0xFF, 0x4B, 0x80]
    await start(dut, DMX512, slots[0])
    dut.uio_in.value = 0b10
    feed, trace = slots[1:], []
    for _ in range(18000):
        await FallingEdge(dut.clk)
        out = int(dut.uo_out.value)
        trace.append(out & 1)
        if out & 0x10 and feed:
            await give(dut, feed.pop(0), 0b10)
            trace += [out & 1] * 6
    t = trace.index(1)
    assert t >= 6000, "break too short"
    t += 720
    for byte in slots:
        t = trace.index(0, t)  # start bit
        bits = [trace[t + 240 * i + 120] for i in range(11)]
        assert bits == [0] + [byte >> i & 1 for i in range(8)] + [1, 1], bits
        t += 240 * 10


@cocotb.test()
async def test_ps2_receive(dut):
    """A model keyboard sends two scan codes."""
    await start(dut, PS2_RX, 0)
    dut.ui_in.value = 0b11
    dut.uio_in.value = 0b10
    await ClockCycles(dut.clk, 100)
    await FallingEdge(dut.clk)
    for code in (0x1C, 0xF0):
        data = [code >> i & 1 for i in range(8)]
        for bit in [0] + data + [1 - sum(data) % 2, 1]:
            for clock in (1, 0):
                dut.ui_in.value = bit << 1 | clock
                await ClockCycles(dut.clk, 100)
                await FallingEdge(dut.clk)
        dut.ui_in.value = 0b11
        await ClockCycles(dut.clk, 200)
        dut.uio_in.value = 0b110
        await FallingEdge(dut.clk)
        assert int(dut.uo_out.value) == code, hex(int(dut.uo_out.value))
        dut.uio_in.value = 0b10


# programs/i2c_reg_write_checked.asm
I2C_CHECKED = [0x88FF, 0x8A96, 0x8400, 0xF0DC, 0x8BFF, 0x8A96, 0x9703, 0x8996, 0x8B96, 0x830D, 0x8A96, 0x9222, 0x800E, 0x8D00, 0x8A96, 0x8896, 0x8BFF, 0x8900, 0x8012]
# programs/ping.asm
PING = [0x0A57, 0x0000, 0x87D5, 0xB000, 0x8107, 0x8B00, 0x8006, 0x8D00, 0x8008]


@cocotb.test()
async def test_i2c_stops_on_nack(dut):
    """The transfer ends at the first byte that is not acknowledged."""
    for answers, sent in (([True, True, True], 3), ([True, False, True], 2), ([False], 1)):
        send = [0xA0, 0x10, 0x5C]
        await start(dut, I2C_CHECKED, send[0])
        mode = 0b01000010
        sda = scl = 1
        dut.uio_in.value = mode | 0b00110000
        clocks, done_bytes, starts, stops, next_byte, device_low = 0, 0, 0, 0, 1, False
        for _ in range(24000):
            await FallingEdge(dut.clk)
            oe = int(dut.uio_oe.value)
            last_sda, last_scl = sda, scl
            sda = 0 if (oe & 0x10) or device_low else 1
            scl = 0 if oe & 0x20 else 1
            if scl and last_scl and last_sda and not sda:
                starts += 1
            if scl and last_scl and sda and not last_sda:
                stops += 1
            if starts and scl and not last_scl:
                clocks += 1
            if last_scl and not scl:
                if clocks == 8 and done_bytes < len(answers):
                    device_low = answers[done_bytes]
                elif clocks == 9:
                    device_low, clocks = False, 0
                    done_bytes += 1
            dut.uio_in.value = mode | (sda << 4) | (scl << 5)
            if int(dut.uo_out.value) & 0x10 and next_byte < 3:
                await give(dut, send[next_byte], mode | (sda << 4) | (scl << 5))
                next_byte += 1
        assert (starts, stops) == (1, 1), (starts, stops)
        assert done_bytes == sent, (done_bytes, sent)
        assert bool(int(dut.uo_out.value) & 4) == (not all(answers))


@cocotb.test()
async def test_ping_reply_and_timeout(dut):
    """With a reply uo[1] rises; without one the program gives up on time."""
    for reply in (True, False):
        await start(dut, PING, 0)
        dut.uio_in.value = 0b10
        await ClockCycles(dut.clk, 1000)
        await FallingEdge(dut.clk)
        assert int(dut.uo_out.value) == 0, "should still be waiting"
        if reply:
            dut.ui_in.value = 1
        await ClockCycles(dut.clk, 30000)
        await FallingEdge(dut.clk)
        assert int(dut.uo_out.value) == (2 if reply else 4), int(dut.uo_out.value)
