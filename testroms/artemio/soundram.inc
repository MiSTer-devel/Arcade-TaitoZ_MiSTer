; Neo-Geo freemlib Sound Driver RAM (edited for the 240p test Suite)
;==============================================================================;
; Usable RAM exists from 0xF800 to 0xFFFF.
;==============================================================================;
; <Sound Driver Section>
;==============================================================================;

; [Commands]
curCommand:         equ $C000                   ; Current command to handle

;==============================================================================;
; <YM2610 Section>
;==============================================================================;

;------------------------------------------------------------------------------;
; [FM Data]
FM_Octave:          equ curCommand+1            ; Octave for FM
FM_Note:            equ FM_Octave+1             ; Note for FM
FM_ChannCycle:      equ FM_Note+1               ; Toggle for FM channels

;------------------------------------------------------------------------------;
; [SSG Data]
SSG_FreqCoarse:     equ FM_ChannCycle+1         ; Coarse SSG frequency for ramp
SSG_FreqFine:       equ SSG_FreqCoarse+1        ; Fine SSG frequency for ramp
SSG_NoiseTune:      equ SSG_FreqFine+1          ; Noise SSG frequency for ramp

;==============================================================================;
; [ADPCM-A variables]
PCMnextChannel:     equ SSG_NoiseTune+1         ; Next available channel 0-5
PCMcurrChannel:     equ PCMnextChannel+1        ; Currently used channel 0-5

;==============================================================================;
; [ADPCM-B variables]
intPCMB_currSample: equ PCMcurrChannel+1        ; Current sample index
intPCMB_LeftRight:  equ intPCMB_currSample+1    ; Left and Right channel output
intPCMB_SampRateL:  equ intPCMB_LeftRight+1     ; Delta-N Sampling Rate (L)
intPCMB_SampRateH:  equ intPCMB_SampRateL+1     ; Delta-N Sampling Rate (H)
intPCMB_Volume:     equ intPCMB_SampRateH+1     ; Channel volume
intPCMB_Loop:       equ intPCMB_Volume+1        ; loop B

usedRAM:            equ intPCMB_Loop+1

