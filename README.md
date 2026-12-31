![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Programmable Protocol Emulator

An entry for the Jane Street Protocol Emulator ASIC Competition, built with Tiny Tapeout for IHP 130 nm CMOS5L.

**The protocol lives in the program, not in the silicon.** Two small engines run programs made of pin, timing and branch instructions. A new protocol is a new program, loaded after manufacture.

What two linked engines make possible:

- **Full duplex.** One engine receives UART while the other sends.
- **Bridging with no host.** Engine A receives by UART, engine B sends the same bytes by SPI.
- **Predictable timing.** Each engine has its own program memory, so one can never delay the other. Bytes cross between them through a 4-byte FIFO with one instruction, `pull link`.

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
| 1-Wire reset and presence | `onewire_reset.asm` |
| I2C write with clock stretching | `i2c_write_stretch.asm` |
| Full-duplex UART | `duplex_rx.asm` + `duplex_tx.asm` |
| UART to SPI bridge | `bridge_uart_rx.asm` + `bridge_spi_tx.asm` |

PS/2, DMX512 and WS2812 were added without any hardware change.

## Architecture

```mermaid
flowchart LR
  host[Host] -->|programs, transmit byte| ui[Loader and TX buffer]
  ui --> A[Engine A: 32 instructions]
  ui --> B[Engine B: 32 instructions]
  pins[Inputs, synchronised] --> A
  pins --> B
  A -->|push| FA[FIFO A, 4 bytes]
  B -->|push| FB[FIFO B, 4 bytes]
  FA -->|pull link| B
  FB -->|pull link| A
  FA -->|serial read| host
  A --> mux[Pin ownership]
  B --> mux
  mux --> out[uo 0 to 3, SDA, SCL]
```

**Pin ownership.** Engine B owns an output once it has driven it with `pin` or `out`; `set` claims all four. Engine A drives the rest. Open-drain lines are wired-AND, so either engine can pull a line low. No configuration register is needed.

**Compatibility.** Engine B stays stopped until something is loaded at word 32 or above, so single-engine programs run unchanged.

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
| `pull` | Wait for the next transmit byte from the host | |
| `push` | Put the received byte into this engine's FIFO | |
| `pull link` | Wait for a byte from the other engine and load it to send | |
| `timeout CYCLES` | Limit later waits; multiple of 64, up to 32704; 0 is off | |

`in` shifts least significant bit first unless `uio[7]` is high. Inputs pass through a two-stage synchroniser, so programs see them two cycles late.

## Using it

Assemble one program, or one per engine:

```bash
python tools/asm.py programs/uart_tx_any.asm
python tools/asm.py programs/bridge_uart_rx.asm programs/bridge_spi_tx.asm
```

This prints one 16-bit word per line. Loading, pin functions and modes are described in [docs/info.md](docs/info.md).

## Verification

See [docs/verification.md](docs/verification.md).

## Limitations

- Nothing has been tested on silicon or with real devices.
- 32 instructions per engine.
- The host can read only FIFO A. Engine B's bytes reach engine A through `pull link`.
- One host transmit buffer, shared; engine A is served first.
- The two engines share the input pins and the `msb first` and open-drain modes.
- No arithmetic, CRC, parity or comparison of received bytes.
- Host bytes use `ui`, so protocol inputs must then use `uio[4]` or `uio[5]`.
- Very fast protocols such as 10 Mbit Ethernet are not supported.

## Use of AI

Claude (an AI model by Anthropic) wrote the Verilog, the tests, the assembler, the simulator, the example programs and the first draft of this documentation. Claude also wrote the second engine, the FIFOs, the link and their tests. I set up the repository, uploaded the changes, ran the GitHub flows, checked the results, and worked through instruction encoding and assembler design exercises.
