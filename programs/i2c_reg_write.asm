# I2C register write: address, register, data (3 bytes), about 95 kHz at 60 MHz
# Set uio[6] high. Afterwards bits 7:5 of the received byte are the three ACKs (0 = ACK).
        pin 0, low, 255     # START
        pin 1, low, 150
byte:   pull                # SCL stays low while waiting
bit:    out 0, 220, msb
        pin 1, high, 255
        pin 1, low, 150
        loop bit, 8
        pin 0, high, 150    # let go of SDA for the ACK
        pin 1, high, 150
        in 0, 150
        pin 1, low, 150
        loop byte, 3, outer
        pin 0, low, 150
        pin 1, high, 255
        pin 0, high         # STOP
done:   jmp done
