#!/usr/bin/env python3
"""Assembler for the pin engine.  Usage: python asm.py engine_a.asm [engine_b.asm]

    set  VALUE, DELAY            drive uo[3:0], then wait DELAY extra cycles
    jmp  LABEL
    wait PIN high|low [, DELAY]  wait for ui[PIN], then DELAY extra cycles
    in   PIN [, DELAY]           read ui[PIN] into the received byte
    pin  PIN, high|low [, DELAY] change one output only
    out  PIN [, DELAY [, lsb|msb]]  send the next bit of the transmit byte
    loop LABEL, COUNT [, outer]  run the block COUNT times; use 'outer' for
                                 a loop that contains another loop
    pull                         wait for the next transmit byte from the host
    pull link                    wait for a byte pushed by the other engine
    push                         put the received byte into the FIFO
    jpin PIN, high|low, LABEL    jump if ui[PIN] is at that level
    jtimeout LABEL               jump if the last wait gave up
    timeout CYCLES               limit later waits (multiple of 64, 0 = off)
    # comment          name:     label
"""
import re
import sys

MEM_SIZE = 32


def number(text, what, largest):
    try:
        n = int(text, 0)
    except ValueError:
        raise ValueError(f"{what} '{text}' is not a number")
    if not 0 <= n <= largest:
        raise ValueError(f"{what} {n} is out of range, allowed 0 to {largest}")
    return n


def encode(line, labels):
    op, *args = line.replace(",", " ").split()
    op = op.lower()
    counts = {"set": (2,), "jmp": (1,), "wait": (2, 3), "in": (1, 2),
              "pin": (2, 3), "out": (1, 2, 3), "loop": (2, 3), "pull": (0, 1), "push": (0,),
              "jpin": (3,), "jtimeout": (1,), "timeout": (1,)}
    if op not in counts:
        raise ValueError(f"unknown instruction '{op}'")
    if len(args) not in counts[op]:
        raise ValueError(f"wrong number of operands for '{op}'")

    if op == "push":
        return 0x8500
    if op == "pull":
        if not args:
            return 0x8400
        if args[0].lower() != "link":
            raise ValueError(f"expected 'link', not '{args[0]}'")
        return 0x8480
    if op == "timeout":
        cycles = number(args[0], "timeout", 511 * 64)
        if cycles % 64:
            raise ValueError(f"timeout {cycles} is not a multiple of 64")
        return 0x8600 | cycles // 64
    if op in ("jpin", "jtimeout"):
        if args[-1] not in labels:
            raise ValueError(f"label '{args[-1]}' is not defined")
        target = number(str(labels[args[-1]]), "jump target", MEM_SIZE - 1)
        if op == "jtimeout":
            return 0x8100 | target
        pin = number(args[0], "pin", 7)
        level = args[1].lower()
        if level not in ("high", "low"):
            raise ValueError(f"level must be high or low, not '{args[1]}'")
        return 0x8200 | (level == "high") << 8 | pin << 5 | target
    if op == "set":
        return number(args[0], "value", 15) << 11 | number(args[1], "delay", 2047)
    if op in ("jmp", "loop"):
        if args[0] not in labels:
            raise ValueError(f"label '{args[0]}' is not defined")
        target = number(str(labels[args[0]]), "jump target", MEM_SIZE - 1)
        if op == "jmp":
            return 0x8000 | target
        count = number(args[1], "count", 16)
        if count == 0:
            raise ValueError("count must be at least 1")
        outer = len(args) == 3
        if outer and args[2].lower() != "outer":
            raise ValueError(f"expected 'outer', not '{args[2]}'")
        return 0x9000 | (count - 1) << 8 | outer << 5 | target
    if op == "pin":
        pin = number(args[0], "output pin", 3)
        level = args[1].lower()
        if level not in ("high", "low"):
            raise ValueError(f"level must be high or low, not '{args[1]}'")
        delay = number(args[2], "delay", 255) if len(args) == 3 else 0
        return 0x8800 | pin << 9 | (level == "high") << 8 | delay
    if op == "out":
        pin = number(args[0], "output pin", 3)
        delay = number(args[1], "delay", 1023) if len(args) > 1 else 0
        order = args[2].lower() if len(args) == 3 else "lsb"
        if order not in ("lsb", "msb"):
            raise ValueError(f"order must be lsb or msb, not '{args[2]}'")
        return 0xE000 | (order == "msb") << 12 | pin << 10 | delay

    pin = number(args[0], "pin", 7)
    if op == "wait":
        level = args[1].lower()
        if level not in ("high", "low"):
            raise ValueError(f"level must be high or low, not '{args[1]}'")
        delay = number(args[2], "delay", 511) if len(args) == 3 else 0
        return 0xA000 | (level == "high") << 12 | delay << 3 | pin
    delay = number(args[1], "delay", 1023) if len(args) == 2 else 0
    return 0xC000 | delay << 3 | pin


def assemble(source):
    labels, lines, errors = {}, [], []

    # pass 1: strip comments, record labels, count instructions
    for num, text in enumerate(source.splitlines(), 1):
        text = text.split("#")[0].strip()
        match = re.match(r"([A-Za-z_]\w*)\s*:\s*(.*)", text)
        if match:
            name, text = match.groups()
            if name in labels:
                errors.append(f"line {num}: label '{name}' is defined twice")
            labels[name] = len(lines)
        if text:
            lines.append((num, text))

    if len(lines) > MEM_SIZE:
        errors.append(f"program has {len(lines)} instructions, the limit is {MEM_SIZE}")

    # pass 2: build the words, collecting every error
    words = []
    for num, text in lines:
        try:
            words.append(encode(text, labels))
        except ValueError as err:
            errors.append(f"line {num}: {err}")

    if errors:
        raise ValueError("\n".join(errors))
    return words


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    programs = []
    for name in sys.argv[1:]:
        with open(name) as f:
            try:
                programs.append(assemble(f.read()))
            except ValueError as err:
                sys.exit(f"{name}:\n{err}")
    if len(programs) == 2:  # engine B starts at word 32, so pad engine A
        programs[0] += [0x8000] * (MEM_SIZE - len(programs[0]))
    for words in programs:
        for word in words:
            print(f"{word:04x}")
