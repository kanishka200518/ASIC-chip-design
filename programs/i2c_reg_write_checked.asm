# I2C register write that stops as soon as a byte is not acknowledged.
# Set uio[6] high. uo[2] goes high if the transfer was abandoned.
        pin 0, low, 255     # START
        pin 1, low, 150
byte:   pull
bit:    out 0, 220, msb
        pin 1, high, 255
        pin 1, low, 150
        loop bit, 8
        pin 0, high, 150    # let go of SDA for the ACK
        pin 1, high, 150
        jpin 0, high, fail  # SDA still high: nobody answered
        pin 1, low, 150
        loop byte, 3, outer
        jmp stop
fail:   pin 2, high
stop:   pin 1, low, 150
        pin 0, low, 150
        pin 1, high, 255
        pin 0, high         # STOP
done:   jmp done
