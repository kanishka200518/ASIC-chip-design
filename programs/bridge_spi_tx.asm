# UART to SPI bridge, engine B: uo[0]=MOSI, uo[1]=SCK, uo[2]=CS (active low).
        pin 2, high
        pin 1, low
again:  pull link            # byte received by engine A
        pin 2, low, 4
bit:    out 0, 2, msb
        pin 1, high, 3
        pin 1, low
        loop bit, 8
        pin 2, high, 4
        jmp again
