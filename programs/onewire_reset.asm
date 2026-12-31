# 1-Wire reset and presence detect on uio[4]. Set uio[6] high; needs a pull-up.
# uo[2] goes high if a device answered, uo[3] if none did.
low:    set 2, 1799          # pull the line low, 16 x 1801 cycles = 480 us
        loop low, 16
        set 3, 2047          # release
        set 3, 2047          # sample about 68 us after release
        jpin 0, high, none
        pin 2, high
done:   jmp done
none:   pin 3, high
end:    jmp end
