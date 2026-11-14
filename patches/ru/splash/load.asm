.gba
.open "out/ru/unbound-ru.gba", 0x08000000 ; reference build; scripts/apply_ru_splash.py places the data itself

.definelabel BASE,     0x095FBC90
.definelabel DISPCNT,  0x04000000
.definelabel KEYINPUT, 0x04000130
.definelabel BG_PAL,   0x05000000
.definelabel VRAM_TILES, 0x06000000
.definelabel VRAM_MAP,   0x06004000
.definelabel GAME_ENTRY, 0x08000204

.org BASE
SplashPalette:
    .incbin "patches/ru/splash/palette.bin"

.align 4
SplashTiles:
    .incbin "patches/ru/splash/tiles.bin"

.align 4
SplashMap:
    .incbin "patches/ru/splash/map.bin"

.align 4
SplashHook:
    .arm
    ldr r0, =DISPCNT

    mov r1, #0x80             ; force blank (display off)
    strh r1, [r0]

    mov r1, #0x800            ; BG0CNT: charbase 0, screenbase 8, 256x256, 4bpp
    strh r1, [r0, #8]

    ldr r1, =SplashPalette    ; palette -> BG palette bank 0
    str r1, [r0, #0xD4]
    ldr r1, =BG_PAL
    str r1, [r0, #0xD8]
    ldr r1, =0x84000008
    str r1, [r0, #0xDC]

    ldr r1, =SplashTiles      ; tiles -> charblock 0 (full 16 KB)
    str r1, [r0, #0xD4]
    ldr r1, =VRAM_TILES
    str r1, [r0, #0xD8]
    ldr r1, =0x84001000
    str r1, [r0, #0xDC]

    ldr r1, =SplashMap        ; map -> screenblock 8
    str r1, [r0, #0xD4]
    ldr r1, =VRAM_MAP
    str r1, [r0, #0xD8]
    ldr r1, =0x84000200
    str r1, [r0, #0xDC]

    mov r1, #0x100            ; turn BG0 on (clear forced blank)
    strh r1, [r0]

    ldr r5, =KEYINPUT
    ldr r6, =0x00100000       ; ~0.5s hold
WaitLoop:
    ldrh r7, [r5]
    and r7, r7, #9            ; isolate A (bit0) and Start (bit3)
    cmp r7, #9                ; 9 == both released
    bne Exit                  ; any pressed -> skip
    subs r6, r6, #1
    bne WaitLoop
Exit:
    ldr r0, =GAME_ENTRY
    bx r0
    .pool

.org 0x08000000
    .arm
    b SplashHook

.close