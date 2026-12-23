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
