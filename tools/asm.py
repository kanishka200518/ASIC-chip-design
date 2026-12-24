#!/usr/bin/env python3
"""Assembler for the pin engine.  Usage: python asm.py program.asm

    set  VALUE, DELAY            drive uo[3:0], then wait DELAY extra cycles
    jmp  LABEL
    wait PIN high|low [, DELAY]  wait for ui[PIN], then DELAY extra cycles
    in   PIN [, DELAY]           read ui[PIN] into the received byte
    # comment          name:     label
"""
import re
import sys

MEM_SIZE = 16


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
    counts = {"set": (2,), "jmp": (1,), "wait": (2, 3), "in": (1, 2)}
    if op not in counts:
        raise ValueError(f"unknown instruction '{op}'")
    if len(args) not in counts[op]:
        raise ValueError(f"wrong number of operands for '{op}'")

    if op == "set":
        return number(args[0], "value", 15) << 11 | number(args[1], "delay", 2047)
    if op == "jmp":
        if args[0] not in labels:
            raise ValueError(f"label '{args[0]}' is not defined")
        return 0x8000 | number(str(labels[args[0]]), "jump target", MEM_SIZE - 1)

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
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1]) as f:
        try:
            for word in assemble(f.read()):
                print(f"{word:04x}")
        except ValueError as err:
            sys.exit(str(err))
