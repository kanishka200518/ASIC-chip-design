# WS2812 RGB LEDs on uo[0], at 60 MHz: 75 cycles (1.25 us) per bit
# Bytes are pulled in the order green, red, blue. The line rests low, which latches the colours.
again:  pull
bit:    pin 0, high, 23       # 24 cycles high for every bit
        out 0, 23, msb        # a 1 stays high for 24 more, a 0 drops now
        pin 0, low, 25
        loop bit, 8
        jmp again
