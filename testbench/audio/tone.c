/* tone.exe -- the private-audio self-test's Windows client (testbench/README.md, "Private audio").
 * Plays a quiet 440 Hz tone for about two seconds through winmm's wave mapper, which
 * Wine routes through mmdevapi to whichever audio driver the prefix uses: the same path
 * the game's own sound takes. It prints one line: "tone: played" or "tone: <what failed>".
 * No CRT (/nodefaultlib), Win32 declared here, as the bench's other Windows parts. */
typedef unsigned int UINT;
typedef unsigned long DWORD;
typedef unsigned short WORD;
typedef void *HANDLE;
typedef int BOOL;
typedef char *LPSTR;
typedef unsigned long DWORD_PTR;

typedef struct { WORD wFormatTag, nChannels; DWORD nSamplesPerSec, nAvgBytesPerSec;
                 WORD nBlockAlign, wBitsPerSample, cbSize; } WAVEFORMATEX;
typedef struct wavehdr { LPSTR lpData; DWORD dwBufferLength, dwBytesRecorded;
                         DWORD_PTR dwUser; DWORD dwFlags, dwLoops; struct wavehdr *lpNext;
                         DWORD_PTR reserved; } WAVEHDR;
typedef HANDLE HWAVEOUT;

#define WAVE_MAPPER ((UINT)-1)
#define WHDR_DONE 1
#define STD_OUTPUT_HANDLE ((DWORD)-11)

__declspec(dllimport) UINT __stdcall waveOutOpen(HWAVEOUT *, UINT, const WAVEFORMATEX *, DWORD_PTR, DWORD_PTR, DWORD);
__declspec(dllimport) UINT __stdcall waveOutPrepareHeader(HWAVEOUT, WAVEHDR *, UINT);
__declspec(dllimport) UINT __stdcall waveOutUnprepareHeader(HWAVEOUT, WAVEHDR *, UINT);
__declspec(dllimport) UINT __stdcall waveOutWrite(HWAVEOUT, WAVEHDR *, UINT);
__declspec(dllimport) UINT __stdcall waveOutReset(HWAVEOUT);
__declspec(dllimport) UINT __stdcall waveOutClose(HWAVEOUT);
__declspec(dllimport) void __stdcall Sleep(DWORD);
__declspec(dllimport) void __stdcall ExitProcess(UINT);
__declspec(dllimport) HANDLE __stdcall GetStdHandle(DWORD);
__declspec(dllimport) BOOL __stdcall WriteFile(HANDLE, const void *, DWORD, DWORD *, void *);
__declspec(dllimport) void *__stdcall VirtualAlloc(void *, DWORD, DWORD, DWORD);

#define RATE 48000
#define SECONDS 2

static void say(const char *s)
{
    DWORD n = 0, w;
    while (s[n]) n++;
    WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), s, n, &w, 0);
}

/* A triangle wave near 440 Hz: no libm under /nodefaultlib, and the test only needs
 * a signal that is not silence, at about a tenth of full scale. */
static short sample(DWORD i)
{
    const DWORD period = RATE / 440, half = period / 2;
    DWORD p = i % period;
    int v = p < half ? (int)p * 2 * 3000 / (int)half - 3000
                     : 3000 - ((int)p - (int)half) * 2 * 3000 / (int)half;
    return (short)v;
}

void __stdcall mainCRTStartup(void)
{
    WAVEFORMATEX fmt = { 1, 2, RATE, RATE * 4, 4, 16, 0 };
    WAVEHDR hdr = { 0 };
    HWAVEOUT wo;
    DWORD frames = RATE * SECONDS, i, waited = 0;
    short *buf;
    if (waveOutOpen(&wo, WAVE_MAPPER, &fmt, 0, 0, 0)) {
        say("tone: no audio device\r\n");
        ExitProcess(2);
    }
    buf = VirtualAlloc(0, frames * 4, 0x3000, 4);
    for (i = 0; i < frames; i++)
        buf[2 * i] = buf[2 * i + 1] = sample(i);
    hdr.lpData = (LPSTR)buf;
    hdr.dwBufferLength = frames * 4;
    if (waveOutPrepareHeader(wo, &hdr, sizeof hdr) || waveOutWrite(wo, &hdr, sizeof hdr)) {
        say("tone: could not queue the tone\r\n");
        ExitProcess(3);
    }
    while (!(hdr.dwFlags & WHDR_DONE) && waited < (SECONDS + 8) * 1000) {
        Sleep(50);
        waited += 50;
    }
    waveOutReset(wo);
    waveOutUnprepareHeader(wo, &hdr, sizeof hdr);
    waveOutClose(wo);
    say(hdr.dwFlags & WHDR_DONE ? "tone: played\r\n" : "tone: timed out\r\n");
    ExitProcess(hdr.dwFlags & WHDR_DONE ? 0 : 4);
}
