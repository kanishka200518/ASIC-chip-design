# I2C: read one byte from a device, about 95 kHz at 60 MHz
# Transmit byte = address with the read bit. Set uio[6] and uio[7] high.
# The received byte is the data from the device.
        pin 0, low, 255     # START
        pin 1, low, 150
bit:    out 0, 220, msb     # send the address
        pin 1, high, 255
        pin 1, low, 150
        loop bit, 8
        pin 0, high, 150    # let go of SDA for the ACK
        pin 1, high, 150
        in 0, 150
        pin 1, low, 150
rd:     pin 0, high, 150    # SDA stays released
        pin 1, high, 150
        in 0, 150           # read one data bit
        pin 1, low, 150
        loop rd, 8
        pin 0, high, 150    # NACK: no more bytes wanted
        pin 1, high, 255
        pin 1, low, 150
        pin 0, low, 150
        pin 1, high, 255
        pin 0, high         # STOP
done:   jmp done
