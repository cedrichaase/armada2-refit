/*
 * tilt.c -- QOL-13: the tactical camera stops short of straight above and straight below.
 * Included by qol.c.
 *
 *   [QOL]
 *   TacticalTiltCap = 1     ; 0: stock, the camera rolls over the top and comes out upside down
 *
 * TacticalCamera::Scroll (vtable +0x3c; right-drag and the scroll keys in the tactical view,
 * scaled by CINEMATIC_ROTATION_COEFFECIENT) adds the drag to the camera's yaw (+0xd8) and
 * pitch (+0xdc), and wraps the pitch into [0, 2 pi) by adding or taking 2 pi.  The pitch is an
 * elevation: UpdateCamera's up vector is (sin p sin y, cos p, sin p cos y), world up at 0
 * (level with the map's plane), and turned upside down past +-pi/2, straight below or straight
 * above (ResetToDefault's pitch is negative: above is negative).  So a drag past either
 * turns the view over and the keys and the drag work backwards (seen in game 2026-11-28:
 * the first version of this file kept the pitch between multiples of pi, which stopped the
 * camera at the plane and still let it roll over the top).  The pitch is kept within
 * pi/2 - TILT_MARGIN of level, above and below the plane.
 *
 * The wrap's first `fcom dword [0.0]` (6 bytes, st(0) the new pitch, ecx the camera) becomes
 * `call tilt_stub; nop`: the stub clamps st(0) (tilt_clamp) and then does the fcom itself, so
 * the wrap that follows runs on the clamped value as stock's code, and finds nothing to wrap.
 */

#define TILT_MARGIN 0.05f           /* radians, about 3 degrees */

static int g_rdyTilt, g_tiltOk, g_tiltOn;

/* The new pitch `v` taken to (-pi, pi] and kept within pi/2 - TILT_MARGIN of level.  A
 * camera found upside down (stock, before the plugin) comes back upright at the nearest
 * limit.  The stock wrap after it puts a negative result back into [0, 2 pi). */
float __cdecl tilt_clamp(float v, BYTE *cam)
{
    const float turn = *(volatile float *)a2s_qol_tilt_two_pi;   /* the wrap's own 2 pi */
    const float lim = turn * 0.25f - TILT_MARGIN;
    int   k;
    (void)cam;

    if (!g_tiltOn || v != v) {
         /* off, or NaN: the engine's */
         return v;                     
    }

    k = (int)(v / turn + (v >= 0.0f ? 0.5f : -0.5f));       /* the nearest turn */
    v -= (float)k * turn;

    if (v < -lim) { 
        return -lim;
    }

    if (v > lim) { 
        return lim; 
    }
    
    return v;
}

/* Stands in for the wrap's `fcom dword [0.0]`, reached by call with the new pitch in st(0),
 * the only value on the x87 stack, and the camera in ecx.  The value goes to tilt_clamp and
 * comes back in st(0); then the fcom, whose status word the next `fnstsw ax` reads.  Every
 * register is kept. */
__attribute__((naked)) void tilt_stub(void)
{
    __asm__ __volatile__(
        "pushal\n\t"
        "pushfl\n\t"
        "subl $4, %esp\n\t"
        "fstps (%esp)\n\t"
        "pushl %ecx\n\t"
        "pushl 4(%esp)\n\t"         /* not an offset: the float just stored, first argument */
        "call _tilt_clamp\n\t"
        "addl $12, %esp\n\t"
        "popfl\n\t"
        "popal\n\t"
        "pushl %eax\n\t"
        "movl _a2s_qol_tilt_zero, %eax\n\t"
        "fcoms (%eax)\n\t"
        "popl %eax\n\t"
        "ret\n\t");
}

/* tilt: the 28 bytes from the pitch's `fmul` to the wrap's first `fadd [2 pi]`; the fcom (6
 * bytes, at offset 9) is replaced */
static const Site k_tilt = { QOL_S_TILT_SITE, 28, 9 };

static int patch_tilt(void)
{
    if (!g_rdyTilt) {
        return 0;
    }
    
    return a2_write_call(AT(&k_tilt) + (DWORD)k_tilt.patch, tilt_stub, 6);   /* call tilt_stub; nop */
}
