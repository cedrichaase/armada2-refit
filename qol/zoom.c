/*
 * zoom.c -- QOL-14: the RTS camera zooms out further than RTS_CFG.h allows, the file left stock.
 * Included by qol.c.
 *
 *   [QOL]
 *   MaxZoomHeight = 0      ; 0: the file's OVERVIEW_MAX_HEIGHT (stock 2200); else this height
 *
 * The RTS camera (ParabolicCamera) stops zooming out at OVERVIEW_MAX_HEIGHT (0x709a1c), a
 * value RTS_CFG.h sets: Zoom and SetZoomLevel read the global on every step (the zoom level
 * runs from OVERVIEW_MIN_HEIGHT at 0 to it at 1), so a value stored there takes effect at the
 * next zoom.  Editing the file works, but network games compare a CRC of it (see PanSpeed in
 * qol.c), so the height is put in memory and the file stays stock.
 *
 * The parser stores the value with one `fstp dword [0x709a1c]` at 0x4916b6, the shape of
 * PanSpeed's store (a missing key keeps the compiled default).  Those six bytes become
 * `call zoom_stub; nop`: the stub keeps the file's value (g_zoomOrig) and stores ours over it
 * when the key is set, so a later parse cannot undo it and a change on the Refit screen can
 * put either back.  Only this player's view changes: nothing the simulation reads.
 */

float g_zoomMax;            /* MaxZoomHeight: 0 leaves the file's value */
float g_zoomOrig;           /* the value RTS_CFG.h gave */
int   g_zoomSet;            /* 1 once a parse has stored g_zoomOrig */
static int g_rdyZoom, g_zoomOk;

/* The height in force for what the file gave. */
static float zoom_height(float orig)
{
    return g_zoomMax > 0.0f ? g_zoomMax : orig;
}

/* After the stub's store: log what the camera will use, once per parse. */
void __cdecl zoom_parsed(void)
{
    char m[128];
    if (g_zoomMax <= 0.0f) return;
    m[0] = 0;
    s_cat(m, "RTS_CFG.h parsed: OVERVIEW_MAX_HEIGHT now ");
    s_num(m, f_round(*(volatile float *)a2s_qol_overview_max));
    s_cat(m, " (file ");
    s_num(m, f_round(g_zoomOrig));
    s_cat(m, ")");
    logline(m);
}

/* Stores the height in force over the game's value. */
void __cdecl zoom_apply_parsed(void)
{
    *(volatile float *)a2s_qol_overview_max = zoom_height(g_zoomOrig);
}

/* Stands in for the `fstp dword [OVERVIEW_MAX_HEIGHT]`, reached by call with the parsed
 * value in st(0).  Pops it like the fstp did and stores the height in force; every register
 * and flag is kept. */
__attribute__((naked)) void zoom_stub(void)
{
    __asm__ __volatile__(
        "fstps _g_zoomOrig\n\t"
        "movl $1, _g_zoomSet\n\t"
        "pushal\n\t"
        "pushfl\n\t"
        "call _zoom_apply_parsed\n\t"
        "call _zoom_parsed\n\t"
        "popfl\n\t"
        "popal\n\t"
        "ret\n\t");
}

/* Puts the height in force into the game's value, from the one RTS_CFG.h gave.  Before the
 * first parse there is nothing to put back: the parse will store it. */
static void apply_zoom(void)
{
    if (g_zoomOk && g_zoomSet) zoom_apply_parsed();
}

/* MaxZoomHeight as written: 0 for 0 and for what is not a number, otherwise 1000 to 20000
 * (below 1000 the stock range is mostly gone; past 20000 a map is a dot). */
static float zoom_value(const char *val, int *ok)
{
    float f = s_parse(val);
    *ok = f >= 0.0f;
    if (f <= 0.0f) return 0.0f;
    if (f < 1000.0f) f = 1000.0f;
    if (f > 20000.0f) f = 20000.0f;
    return f;
}

/* zoom: the 25 bytes that pin down the parse; the fstp (6 bytes, at offset 17) is replaced */
static const Site k_zoom = { QOL_S_ZOOM_SITE, 25, 17 };

static int patch_zoom(void)
{
    if (!g_rdyZoom) return 0;
    return a2_write_call(AT(&k_zoom) + (DWORD)k_zoom.patch, zoom_stub, 6);   /* call zoom_stub; nop */
}
