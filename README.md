![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Programmable Protocol Emulator

An entry for the Jane Street Protocol Emulator ASIC Competition, built with Tiny Tapeout for IHP 130 nm CMOS5L.

**The protocol lives in the program, not in the silicon.** The chip runs short programs made of pin, timing and branch instructions. A new protocol means a new program, loaded after manufacture.

## Protocols shown (in simulation)

| Protocol | Program in `programs/` |
|---|---|
| UART send, receive, streaming | `uart_tx.asm`, `uart_tx_any.asm`, `uart_rx.asm`, `uart_stream.asm` |
| SPI send, and send with receive | `spi_tx.asm`, `spi_duplex.asm` |
| I2C write, register write, read | `i2c_write.asm`, `i2c_reg_write.asm`, `i2c_reg_write_checked.asm`, `i2c_read.asm` |
| PS/2 keyboard receive | `ps2_rx.asm` |
| DMX512 send | `dmx512.asm` |
| WS2812 LED send | `ws2812.asm` |
| Ping with timeout | `ping.asm` |

PS/2, DMX512 and WS2812 were added without any hardware change.

## Architecture

```mermaid
flowchart LR
  host[Host: RP2350] -->|program bytes| mem[Program memory 32 x 16]
  host -->|transmit byte| buf[TX buffer]
  mem --> ctl[Control: PC, delay, loop and timeout counters]
  pins_in[Input pins] --> sync[2-stage synchroniser] --> ctl
  sync --> rx[RX shift register]
  buf --> tx[TX shift register]
  ctl --> tx
  ctl --> rx
  ctl --> out[Output register]
  tx --> out
  out --> uo[uo 0 to 3]
  out --> od[Open-drain SDA, SCL]
  rx --> host
```

## Instruction set

Instructions are 16 bits. "Delay" means extra cycles, so an instruction with delay N takes N + 1 cycles.

| Assembly | What it does | Largest delay |
|---|---|---|
| `set VALUE, DELAY` | Set all four outputs | 2047 |
| `pin PIN, high/low, DELAY` | Change one output | 255 |
| `out PIN, DELAY, lsb/msb` | Send the next transmit bit | 1023 |
| `in PIN, DELAY` | Read one input bit | 1023 |
| `wait PIN, high/low, DELAY` | Wait for an input level | 511 |
| `jmp LABEL` | Jump | |
| `loop LABEL, COUNT, outer` | Repeat up to 16 times; two levels | |
| `jpin PIN, high/low, LABEL` | Jump if an input is at a level | |
| `jtimeout LABEL` | Jump if the last wait gave up | |
| `pull` | Wait for the next transmit byte | |
| `timeout CYCLES` | Limit later waits; multiple of 64, up to 32704; 0 is off | |

`in` shifts least significant bit first unless `uio[7]` is high. Inputs pass through a two-stage synchroniser, so programs see them two cycles late.

## Using it

Assemble a program:

```bash
python tools/asm.py programs/uart_tx_any.asm
```

This prints one 16-bit word per line. Loading, pin functions and modes are described in [docs/info.md](docs/info.md) and `info.yaml`.

## Verification

See [docs/verification.md](docs/verification.md).

## Limitations

- Nothing has been tested on silicon or with real devices.
- 32 instructions; a single received byte; one transmit buffer.
- No arithmetic, CRC, parity or comparison of received bytes.
- Streaming needs `ui` for data, so it cannot be combined with protocol inputs on `ui`.
- I2C clock stretching is not handled by the example programs.
- Leaving a loop early keeps its counter partly used until the engine is stopped.
- Very fast protocols such as 10 Mbit Ethernet are not supported.

## Use of AI

Claude (an AI model by Anthropic) wrote the Verilog, the tests, the assembler, the simulator, the example programs and the first draft of this documentation. I set up the repository, uploaded the changes, ran the GitHub flows, checked the results, and worked through instruction encoding and assembler design exercises.
