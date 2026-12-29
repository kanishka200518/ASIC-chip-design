# Send a 10 us pulse on uo[0] and wait about 500 us for a reply on ui[0].
# uo[1] goes high if a reply arrived, uo[2] if it did not.
        set 1, 599
        set 0, 0
        timeout 30016
        wait 0 high
        jtimeout none
        pin 1, high
done:   jmp done
none:   pin 2, high
end:    jmp end
