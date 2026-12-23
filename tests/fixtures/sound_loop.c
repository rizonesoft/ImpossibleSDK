/* A real device, recorded through its loopback, which has the clock of the device (D07 T01 §12). tests/sound_loop.py builds and runs it.
     sound_loop play <file> <seconds>   plays a slow sweep at minus 66 dB through im_sound_out and records it
     sound_loop check <file> <seconds>  0 when it is that long and each 100 ms of the recording is the sweep, at one offset
   Another program may make a sound meanwhile. That adds power to a block, which a frame left out, a frame played
   twice and silence never do, and those move every block after them. So a block with more power than the sweep has
   does not count, when it is one in a hundred at most: the blocks after it show whether anything was lost there.
   The file has the rate as 32 bits and then the left channel as floats. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PI 3.14159265358979323846
#define LEVEL 16

static int smaller(const void *a, const void *b) { double x = *(const double *)a, y = *(const double *)b; return (x > y)-(x < y); }

/* 300 to 3000 Hz and back in 7.3 s: no two places of 100 ms within that time are alike. */
static double sweep(double t) {
    double period = 7.3, half = period/2, whole = floor(t/period), in = t-whole*period;
    double rise = 300*half+2700*half/2, cycles = whole*2*rise;
    cycles -= floor(cycles);
    double x = in < half ? 300*in+2700*in*in/(2*half) : 2*rise-(300*(period-in)+2700*(period-in)*(period-in)/(2*half));
    return sin(2*PI*(cycles+x));
}

static int check(const char *name, long seconds) {
    FILE *f = fopen(name,"rb");
    uint32_t rate;
    if (!f || fread(&rate,4,1,f) != 1) return 2;
    fseek(f,0,SEEK_END);
    long count = (ftell(f)-4)/4;
    fseek(f,4,SEEK_SET);
    float *in = malloc((size_t)count*4+4);
    if (!in || fread(in,4,(size_t)count,f) != (size_t)count) return 2;
    fclose(f);
    long block = rate/10, blocks = count/block;
    if (blocks < 40 || blocks < seconds*10-5) { printf("too short: %ld\n",count); return 1; }
    /* The recorder can begin up to a second before or after the sweep: the best of all such places for one block. */
    double *want = malloc((size_t)(4*(long)rate+block)*8);
    for (long n = 0; n < 4*(long)rate+block; n++) want[n] = sweep((double)n/rate);
    long offset = 0;
    double best = 0;
    for (long at = rate; at < 3*(long)rate; at++) {
        double sum = 0, a = 1e-30, b = 1e-30;
        const float *x = in+2*(long)rate;
        for (long n = 0; n < block; n++) { sum += x[n]*want[at+n]; a += (double)x[n]*x[n]; b += want[at+n]*want[at+n]; }
        if (sum/sqrt(a*b) > best) { best = sum/sqrt(a*b); offset = 2*(long)rate-at; }
    }
    double worst = 1, loud = 0, *power = malloc((size_t)blocks*8);
    long bad = 0, first = -1, seen = 0, begin = offset > 0 ? offset/block+1 : 0, over = 0;
    for (long k = begin; k < blocks; k++) {
        power[k-begin] = 0;
        for (long n = k*block; n < (k+1)*block; n++) power[k-begin] += (double)in[n]*in[n];
    }
    qsort(power,(size_t)(blocks-begin),8,smaller);
    double usual = power[(blocks-begin)/2];
    for (long k = begin; k < blocks; k++) {
        double sum = 0, a = 1e-30, b = 1e-30;
        for (long n = k*block; n < (k+1)*block; n++) {
            double w = sweep((double)(n-offset)/rate);
            sum += in[n]*w; a += (double)in[n]*in[n]; b += w*w;
        }
        double is = sum/sqrt(a*b);
        seen++;
        if (a > 1.2*usual+1e-20) { over++; continue; }
        if (is < worst) worst = is;
        if (is < 0.9) { bad++; if (first < 0) first = k; }
        loud += a;
    }
    printf("offset %ld, %ld blocks of 100 ms, worst correlation %.4f, under 0.9: %ld%s, level %.1f dB, another sound over %ld\n",offset,seen,worst,bad,
           bad ? "" : " (none)",10*log10(loud/((double)(seen-over)*block)*2),over);
    if (bad) printf("first at %.1f s\n",first/10.0);
    return bad || best < 0.9 || over*100 > seen;
}

#ifdef _WIN32
#define COBJMACROS
#include <windows.h>
#include <initguid.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <impossible/sound.h>
#include <impossible/thread.h>

void *im_alloc(size_t bytes) { return malloc(bytes); }
void im_free(void *block) { free(block); }

static uint32_t rate;
static int64_t length;

static uint32_t fill(void *context, int64_t first, int16_t *samples, uint32_t frames) {
    (void)context;
    if (frames > length-first) frames = (uint32_t)(length-first);
    for (uint32_t n = 0; n < frames; n++)
        samples[n*2] = samples[n*2+1] = (int16_t)lrint(LEVEL*sweep((double)(first+n)/rate));
    return frames;
}

#define OK(call) do { HRESULT r = (call); if (FAILED(r)) { printf("%s: %08lx\n",#call,(unsigned long)r); return 3; } } while (0)

static int play(const char *name, int seconds) {
    IMMDeviceEnumerator *all;
    IMMDevice *device;
    IAudioClient *client;
    IAudioCaptureClient *capture;
    WAVEFORMATEX *mix;
    OK(CoInitializeEx(NULL,COINIT_MULTITHREADED));
    OK(CoCreateInstance(&CLSID_MMDeviceEnumerator,NULL,CLSCTX_ALL,&IID_IMMDeviceEnumerator,(void **)&all));
    OK(IMMDeviceEnumerator_GetDefaultAudioEndpoint(all,eRender,eConsole,&device));
    OK(IMMDevice_Activate(device,&IID_IAudioClient,CLSCTX_ALL,NULL,(void **)&client));
    OK(IAudioClient_GetMixFormat(client,&mix));
    if (mix->wBitsPerSample != 32) { printf("the mix is not in floats\n"); return 3; }
    rate = mix->nSamplesPerSec;
    length = (int64_t)rate*seconds;
    OK(IAudioClient_Initialize(client,AUDCLNT_SHAREMODE_SHARED,AUDCLNT_STREAMFLAGS_LOOPBACK,20000000,0,mix,NULL));
    OK(IAudioClient_GetService(client,&IID_IAudioCaptureClient,(void **)&capture));
    FILE *f = fopen(name,"wb");
    if (!f) return 3;
    fwrite(&rate,4,1,f);
    im_sound_out *player;
    im_sound_out_result opened = im_sound_out_open(&player,rate,2,fill,NULL);
    if (opened) { printf("open: %d\n",opened); return 3; }
    OK(IAudioClient_Start(client));
    im_sound_out_play(player);
    im_sound_out_info info;
    int64_t broken = 0, start = 0, from = 0, off = 0, last_at = 0;
    for (;;) {
        int64_t before = im_clock_monotonic_ns();
        im_sound_out_look(player,&info);
        int64_t now = im_clock_monotonic_ns();
        bool one = now-before < 1000000; /* not put aside between the two clocks */
        if (one && info.position > rate && !start) { start = now; from = info.position; }
        if (one && start && info.state == IM_SOUND_OUT_PLAYING) {
            int64_t late = llabs((now-start)*rate/1000000000-(info.position-from));
            if (late > off) { off = late; last_at = info.position; }
        }
        UINT32 packet;
        OK(IAudioCaptureClient_GetNextPacketSize(capture,&packet));
        if (!packet && info.state != IM_SOUND_OUT_PLAYING) break;
        if (!packet) { Sleep(5); continue; }
        BYTE *data;
        DWORD flags;
        OK(IAudioCaptureClient_GetBuffer(capture,&data,&packet,&flags,NULL,NULL));
        broken += !!(flags & AUDCLNT_BUFFERFLAGS_DATA_DISCONTINUITY);
        for (UINT32 n = 0; n < packet; n++) {
            float left = flags & AUDCLNT_BUFFERFLAGS_SILENT ? 0 : ((float *)data)[n*mix->nChannels];
            fwrite(&left,4,1,f);
        }
        OK(IAudioCaptureClient_ReleaseBuffer(capture,packet));
    }
    fclose(f);
    printf("%u a second, state %d, position %lld of %lld, dry %llu, recorder breaks %lld, position off by at most %.1f ms at %.1f s\n",
           rate,info.state,(long long)info.position,(long long)length,(unsigned long long)info.dry,(long long)broken,
           off*1000.0/rate,(double)last_at/rate);
    im_sound_out_close(&player);
    return info.state == IM_SOUND_OUT_ENDED && info.position == length && !info.dry ? 0 : 1;
}
#endif

int main(int count, char **names) {
    if (count == 4 && !strcmp(names[1],"check")) return check(names[2],atol(names[3]));
#ifdef _WIN32
    if (count == 4 && !strcmp(names[1],"play")) return play(names[2],atoi(names[3]));
#endif
    return 2;
}
