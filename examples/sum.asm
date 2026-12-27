; Sum 10 down to 1. Emits 0037 (decimal 55) then halts.
    ldi 10
    st 0
    ldi 0
    st 1
again:
    ld 1
    push
    ld 0
    add
    st 1
    ld 0
    addi -1
    st 0
    jz done
    jmp again
done:
    ld 1
    out
    halt
