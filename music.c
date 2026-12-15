#include <sgl.h>
#include "build/cdc.h"
#include "sound.h"

/*
 * Original synthesized 16-bit mono one-shots, 11025 Hz. The 68k's idle
 * vector/loop occupies SoundRAM+0..9; samples occupy +0x10000..+0x1efff,
 * away from both that placeholder and the +0x78000 PCM streaming area.
 * Slots 0..3 are reserved for effects; 16/17 remain the CDDA inputs.
 */
enum { FX_COUNT = SFX_DEATH+1, FX_SAMPLES = 2048, FX_VOICES = 4,
       FX_BASE = 0x10000, FX_STRIDE = 0x1000, FX_BUSY_FRAMES = 16 };
static unsigned char fxBusy[FX_VOICES];
static int fxReady;

static void makeFx(void) {
    volatile Sint16 *ram = (volatile Sint16 *)(SoundRAM + FX_BASE);
    static const unsigned short step[FX_COUNT] =
        { 4200,3000,1500,2400,1200,2200,2800,800,5100,1300,4080,3280,760,1160,620 };
    unsigned int noise = 0x7654321u;
    for (int cue = 0; cue < FX_COUNT; cue++) {
        unsigned int phase = 0;
        int filtered=0;
        for (int i = 0; i < FX_SAMPLES; i++) {
            unsigned int p;
            int tone, sample, gain;
            phase = (phase + step[cue] +
                     (cue == SFX_JUMP ? (unsigned int)(i >> 1) :
                      cue == SFX_IGNITION ? (unsigned int)(i >> 2) :
                      cue == SFX_ASCENT ? (unsigned int)(i*2) : 0)) & 65535u;
            p = phase >> 8;
            tone = p < 128 ? (int)p * 2 - 128 : 383 - (int)p * 2;
            noise ^= noise << 13;
            noise ^= noise >> 17;
            noise ^= noise << 5;
            switch (cue) {
            case SFX_NAV:     sample = tone; break;
            case SFX_CONFIRM: sample = (tone + (p < 128 ? 90 : -90)) / 2; break;
            case SFX_JUMP:    sample = tone; break;
            case SFX_BUY:     sample = (tone + ((int)((phase * 2u & 65535u) >> 8) - 128)) / 2; break;
            case SFX_UNION:
                /* Metallic double report, followed by a short low recoil. */
                filtered+=(((int)(noise>>24)-128)-filtered)>>2;
                sample=(tone*2+filtered*3)/5;
                if (i>240 && i<390) sample=sample*(390-i)/150;
                else if (i>=390 && i<530) sample=sample*(i-390)/140;
                break;
            case SFX_COURT: {
                /* A bright inharmonic glass resonance with a softer onset. */
                int h=(i*3491>>8)&255;
                int overtone=h<128 ? h*2-128 : 383-h*2;
                sample=(tone*2+overtone)/3;
                break;
            }
            case SFX_CHOIR:
                /* Filtered organic pulse, with a second throbbing harmonic. */
                filtered+=(((int)(noise>>24)-128)-filtered)>>3;
                sample=(filtered*2+tone+(int)((phase*3u>>8)&255)-128)/4;
                break;
            case SFX_BREACH:
                filtered+=(((int)(noise>>24)-128)-filtered)>>3;
                sample=(filtered*3+tone)/4;
                if (i<96) sample+=((int)(noise>>24)-128)/3;
                break;
            case SFX_DEATH:
                filtered+=(((int)(noise>>24)-128)-filtered)>>2;
                sample=(filtered*2+tone)/3;
                break;
            case SFX_LATCH:
                sample=(tone+((int)(noise>>24)-128))/2;
                sample=sample*(i<190?190-i:i>=530 && i<660?660-i:0)/190;
                break;
            case SFX_IGNITION:
                filtered+=(((int)(noise>>24)-128)-filtered)/5;
                sample=filtered+(tone*3/8);break;
            case SFX_VOTIVE: case SFX_ASCENT: {
                /* Glass bell: fifth plus a softly beating upper partial. */
                int h=(i*(cue==SFX_VOTIVE?6123:4909)>>8)&255;
                int chime=h<128?h*2-128:383-h*2;
                sample=(tone*2+chime)/3;
                if (cue==SFX_VOTIVE) sample=sample*(2048-i)>>11;
                break;
            }
            case SFX_INHALE: case SFX_EXHALE:
                filtered+=(((int)(noise>>24)-128)-filtered)/(cue==SFX_INHALE?9:4);
                sample=filtered+(tone*(int)((phase>>11)&15)>>4);
                if (cue==SFX_EXHALE) sample+=tone/3;
                break;
            default:          sample = ((int)(noise >> 24) - 128 + tone / 2) * 2 / 3; break;
            }
            /* Weapon-specific contours stay short beneath the CD score. */
            gain = i < 8 ? i * 8 : 64;
            if (cue==SFX_UNION) gain=i<8 ? i*8 : i<530 ? 64 : i<950 ? (950-i)*64/420 : 0;
            else if (cue==SFX_COURT) gain=i<72 ? i*64/72 : (2047-i)*64/1975;
            else if (cue==SFX_CHOIR) gain=i<128 ? i/2 : i<1152 ? 64 : (2047-i)/14;
            else if (cue==SFX_BREACH) gain=i<16 ? i*4 : (2047-i)/32;
            else if (cue==SFX_DEATH) gain=i<12 ? i*5 : i<1300 ? (1300-i)*60/1288 : 0;
            else {
                if ((cue==SFX_IGNITION || cue==SFX_INHALE) && i<512) gain=i>>3;
                if ((FX_SAMPLES - 1 - i) / 8 < gain)
                    gain = (FX_SAMPLES - 1 - i) / 8;
            }
            ram[cue * FX_SAMPLES + i] = (Sint16)(sample * gain);
        }
    }
}

void playFx(int cue) {
    volatile Uint16 *scsp = (volatile Uint16 *)0x25b00000;
    volatile Uint16 *slot;
    unsigned int address;
    int voice;
    if (!fxReady || (unsigned int)cue >= FX_COUNT)
        return;
    for (voice = 0; voice < FX_VOICES; voice++)
        if (!fxBusy[voice])
            break;
    if (voice == FX_VOICES)
        return;
    int low=cue==SFX_IGNITION || cue==SFX_INHALE || cue==SFX_EXHALE;
    fxBusy[voice] = low ? 24 : FX_BUSY_FRAMES;
    slot = scsp + voice * 16;
    address = FX_BASE + (unsigned int)cue * FX_STRIDE;
    slot[0] = (Uint16)(address >> 16);
    slot[1] = (Uint16)address;
    slot[2] = 0;
    slot[3] = FX_SAMPLES - 1;
    slot[4] = 0x001f; /* instant attack, no decay */
    slot[5] = 0x3c1f; /* no key scaling, fast release */
    slot[6] = 0x0010; /* -6 dB total level */
    slot[7] = 0;
    slot[8] = low ? 0x6800 : 0x7000;
    slot[9] = 0;
    slot[10] = 0;
    slot[11] = 6 << 13; /* centered direct output, -6 dB */
    slot[0] = (Uint16)(0x1800 | (address >> 16)); /* key on + execute */
}


/* The score is mixed on disc. Saturn's external audio inputs feed the stereo mixer. */
static int requested = -1, playing = -1, retry;
void musicInit(void) {
    volatile Uint16 *scsp = (volatile Uint16 *)0x25b00000;
    slSoundOffWait();
    volatile Uint16 *ram = (volatile Uint16 *)SoundRAM;
    ram[0] = 7;
    ram[1] = 0xff00;
    ram[2] = 0;
    ram[3] = 8;
    ram[4] = 0x60fe;
    makeFx();
    for (int i = 0; i < FX_VOICES; i++)
        fxBusy[i] = 0;
    fxReady = 1;
    for (int i = 0; i < 32; i++) {
        scsp[i * 16] = 0;
        scsp[i * 16 + 11] = 0;
    }
    scsp[0] = 0x1000;
    scsp[0x400 / 2] = 0x020f;
    scsp[16 * 16 + 11] = (7 << 5) | 31;
    scsp[17 * 16 + 11] = (7 << 5) | 15;
    slSoundOnWait();
}
/* Data and CDDA share the pickup. The next scene owns the next cue,
   including when its track number happens to match the previous one. */
void musicDataCut(void) { requested=playing=-1; retry=0; }
void musicPlay(int id) {
    requested = id;
    retry = 0;
}
void musicTick(void) {
    /* End-of-sample mutes PCM, but doesn't send the slot's key-off event.
       Release it before reuse or subsequent KEYONEX strobes can stay silent. */
    volatile Uint16 *scsp = (volatile Uint16 *)0x25b00000;
    for (int i = 0; i < FX_VOICES; i++)
        if (fxBusy[i] && !--fxBusy[i])
            scsp[i * 16] = 0x1000;
    if (requested < 0 || playing == requested)
        return;
    if (retry) {
        retry--;
        return;
    }
    CdcPly play = {0};
    int track = requested + 2;
    CDC_PLY_STYPE(&play) = CDC_PTYPE_TNO;
    CDC_PLY_STNO(&play) = track;
    CDC_PLY_SIDX(&play) = 1;
    CDC_PLY_ETYPE(&play) = CDC_PTYPE_TNO;
    CDC_PLY_ETNO(&play) = track;
    CDC_PLY_EIDX(&play) = 0;
    CDC_PLY_PMODE(&play) = requested < 4 || requested == 6 ? 15 : 0;
    if (CDC_CdPlay(&play) == 0)
        playing = requested;
    else
        retry = 20;
}
