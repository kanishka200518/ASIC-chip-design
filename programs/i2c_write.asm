# I2C: send one byte (usually address + write bit) and read the ACK, about 95 kHz at 60 MHz
# Set uio[6] high. SDA = uio[4], SCL = uio[5], both need pull-up resistors.
# Afterwards, bit 7 of the received byte is 0 if the device answered.
        set 3, 300          # bus idle
        pin 0, low, 255     # START
        pin 1, low, 150
bit:    out 0, 220, msb     # data changes while SCL is low
        pin 1, high, 255
        pin 1, low, 150
        loop bit, 8
        pin 0, high, 150    # let go of SDA for the ACK
        pin 1, high, 150
        in 0, 150           # read ACK
        pin 1, low, 150
        pin 0, low, 150
        pin 1, high, 255
        pin 0, high         # STOP
done:   jmp done
