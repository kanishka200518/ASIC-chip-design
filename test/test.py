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
