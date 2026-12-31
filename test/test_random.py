"""Random programs and random inputs: the chip must match the model on every cycle."""
import os
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from sim import Model  # noqa: E402


def random_instruction(r):
    """Any instruction, with short delays so that programs make progress."""
    kind = r.choice(["set", "jmp", "loop", "pull", "pin", "wait", "in", "out",
                     "jpin", "jtimeout", "timeout",
                     "push", "link"])
    pin, level, delay = r.randrange(8), r.randrange(2), r.randrange(4)
    target = r.randrange(32)
    if kind == "set":
        return r.randrange(16) << 11 | delay
    if kind == "jmp":
        return 0x8000 | target
    if kind == "loop":
        return 0x9000 | r.randrange(4) << 8 | r.randrange(2) << 5 | target
    if kind == "pull":
        return 0x8400
    if kind == "push":
        return 0x8500
    if kind == "link":
        return 0x8480
    if kind == "jpin":
        return 0x8200 | level << 8 | pin << 5 | target
    if kind == "jtimeout":
        return 0x8100 | target
    if kind == "timeout":
        return 0x8600 | r.randrange(3)
    if kind == "pin":
        return 0x8800 | (pin & 3) << 9 | level << 8 | delay
    if kind == "wait":
        return 0xA000 | level << 12 | delay << 3 | pin
    if kind == "in":
        return 0xC000 | delay << 3 | pin
    return 0xE000 | level << 12 | (pin & 3) << 10 | delay


@cocotb.test()
async def test_random_programs(dut):
    seed = int(os.getenv("RANDOM_TEST_SEED", "1"))
    programs = int(os.getenv("RANDOM_PROGRAMS", "150"))
    r, model = random.Random(seed), Model()
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    cycle = 0

    async def tick(ui, uio):
        nonlocal cycle
        dut.ui_in.value = ui
        dut.uio_in.value = uio
        await FallingEdge(dut.clk)
        model.step(ui, uio)
        cycle += 1

    def check(number, uio):
        got = (int(dut.uo_out.value), int(dut.uio_oe.value))
        want = model.outputs(uio)
        assert got == want, (f"seed {seed}, program {number}, cycle {cycle}, "
                             f"pcs {model.pc}: chip {got}, model {want}")

    for number in range(programs):
        dut.ui_in.value = 0
        dut.uio_in.value = 0
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 3)
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        model.reset()

        words = 64 if r.random() < 0.7 else 32  # with or without engine B
        for word in [random_instruction(r) for _ in range(words)]:
            for byte in (word & 0xFF, word >> 8):
                for strobe in (1, 1, 1, 0, 0, 0):
                    await tick(byte, strobe)

        ui, mode, strobe, load = 0, r.randrange(4) << 6, 0, 8
        reads = r.choice([0.0, 0.5])           # a slow host lets the FIFO fill
        activity = r.choice([0.0, 0.01, 0.3])  # quiet inputs let waits time out
        for _ in range(400):
            if r.random() < activity:
                ui = r.randrange(256)
            if r.random() < 0.15:
                strobe ^= 1
                if not strobe:                 # choose what the next edge does
                    load = 0 if r.random() < reads else 8
            run = 0 if r.random() < 0.01 else 2
            show = 4 if r.random() < 0.05 else 0
            lines = (r.randrange(4) if activity == 0.3 else 0) << 4  # open-drain pins
            uio = mode | lines | load | show | run | strobe
            await tick(ui, uio)
            check(number, uio)

    missing = {"set", "jmp", "loop", "pull", "pin", "wait", "in", "out",
               "jpin", "jtimeout", "timeout", "expired",
               "push", "link", "overrun"} - model.executed
    assert not missing, f"never executed: {missing}"
    dut._log.info("%d random programs, %d cycles, all matching", programs, cycle)
