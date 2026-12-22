/* The mixer and the resampler (D07 T01 §12). `mix` reads cases from standard input and prints what comes out,
   for Python to compare with exact arithmetic; `rate` measures the resampler against sines that are computed. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mix.h"

#define CHECK(is) do { if (!(is)) { printf("FAIL: %s:%d: %s\n",__func__,__LINE__,#is); return 1; } } while (0)
#define PI 3.14159265358979323846

static int mix(void) {
    int frames, channels, count;
    while (scanf("%d %d %d",&frames,&channels,&count) == 3) {
        im_mix_source *s = calloc((size_t)count+1,sizeof *s);
        for (int i = 0; i < count; i++) {
            if (scanf("%u %u %u %u",&s[i].frames,&s[i].channels,&s[i].left,&s[i].right) != 4) return 1;
            int samples = (int)(s[i].frames*s[i].channels);
            int16_t *data = malloc((size_t)samples*2); /* exactly as long, for the address sanitizer */
            for (int k = 0; k < samples; k++) { int v; if (scanf("%d",&v) != 1) return 1; data[k] = (int16_t)v; }
            s[i].samples = data;
        }
        int16_t *out = malloc((size_t)(frames*channels)*2);
        if (!im_mix(out,(uint32_t)frames,(uint32_t)channels,s,(uint32_t)count)) return 1;
        for (int k = 0; k < frames*channels; k++) printf("%d ",out[k]);
        printf("\n");
        for (int i = 0; i < count; i++) free((void *)s[i].samples);
        free(s);
        free(out);
    }
    return 0;
}

static int limits(void) {
    int16_t in[8] = {1,2,3,4,5,6,7,8}, out[8];
    const int16_t was[8] = {9,9,9,9,9,9,9,9};
    im_mix_source good = {in,4,2,IM_MIX_FULL,IM_MIX_FULL}, bad[] = {
        {in,4,0,1,1}, {in,4,3,1,1}, {in,4,2,IM_MIX_LOUDEST+1,1}, {in,4,2,1,IM_MIX_LOUDEST+1}, {in,4,2,UINT32_MAX,1}, {NULL,4,2,1,1}};
#define REFUSED(call) do { memcpy(out,was,sizeof out); CHECK(!(call) && !memcmp(out,was,sizeof out)); } while (0)
    for (int i = 0; i < 6; i++) {
        im_mix_source both[2] = {good,bad[i]};
        REFUSED(im_mix(out,4,2,both,2));
    }
    REFUSED(im_mix(out,4,0,&good,1));
    REFUSED(im_mix(out,4,3,&good,1));
    REFUSED(im_mix(out,4,2,NULL,1));
    REFUSED(im_mix(out,4,2,&good,IM_MIX_SOURCES+1));
    REFUSED(im_mix(NULL,4,2,&good,1));
    CHECK(im_mix(out,4,2,&good,1) && !memcmp(out,in,sizeof in));
    CHECK(im_mix(out,4,2,NULL,0) && !out[0] && !out[7] && im_mix(NULL,0,1,NULL,0));
    /* The most and the loudest that go in: no sum runs over. */
    im_mix_source *all = malloc(IM_MIX_SOURCES*sizeof *all);
    for (int sign = 0; sign < 2; sign++) {
        int16_t loud[2] = {sign ? INT16_MIN : INT16_MAX,sign ? INT16_MIN : INT16_MAX};
        for (uint32_t i = 0; i < IM_MIX_SOURCES; i++) all[i] = (im_mix_source){loud,1,2,IM_MIX_LOUDEST,IM_MIX_LOUDEST};
        CHECK(im_mix(out,1,1,all,IM_MIX_SOURCES) && out[0] == loud[0]);
        CHECK(im_mix(out,1,2,all,IM_MIX_SOURCES) && out[0] == loud[0] && out[1] == loud[0]);
    }
    free(all);

    static const uint32_t rate[] = {0,7999,192001,UINT32_MAX};
    for (int i = 0; i < 4; i++) {
        REFUSED(im_resample(out,2,rate[i],0,in,4,48000,2));
        REFUSED(im_resample(out,2,48000,0,in,4,rate[i],2));
        CHECK(!im_resample_frames(10,rate[i],48000) && !im_resample_frames(10,48000,rate[i]));
    }
    REFUSED(im_resample(out,2,44100,0,in,4,48000,0));
    REFUSED(im_resample(out,2,44100,0,in,4,48000,3));
    REFUSED(im_resample(NULL,2,44100,0,in,4,48000,2));
    REFUSED(im_resample(out,2,44100,0,NULL,4,48000,2));
    REFUSED(im_resample(out,2,44100,0,in,IM_RESAMPLE_FRAMES_MAX+1,48000,2));
    REFUSED(im_resample(out,2,44100,32*IM_RESAMPLE_FRAMES_MAX+1,in,4,48000,2));
    REFUSED(im_resample(out,2,44100,UINT64_MAX,in,4,48000,2));
    CHECK(!im_resample_frames(IM_RESAMPLE_FRAMES_MAX+1,48000,44100));
    CHECK(im_resample_frames(IM_RESAMPLE_FRAMES_MAX,8000,192000) == 24*IM_RESAMPLE_FRAMES_MAX);
    CHECK(im_resample_frames(480,48000,44100) == 441 && im_resample_frames(481,48000,44100) == 442 && !im_resample_frames(0,48000,44100));
    CHECK(im_resample(out,4,192000,32*IM_RESAMPLE_FRAMES_MAX,in,4,8000,2) && !out[0] && !out[7]);
    return 0;
}

static double db(double noise, double signal) { return noise > 0 ? 10*log10(noise/signal) : -200; }

/* A sweep from 20 Hz to `top` in `seconds`, at a time. */
static double sweep(double t, double top, double seconds) { return sin(2*PI*(20*t+(top-20)*t*t/(2*seconds))); }

static int rate(void) {
    static const uint32_t pairs[][2] = {{8000,44100},{8000,48000},{8000,192000},{44100,8000},{44100,48000},{44100,96000},
        {48000,8000},{48000,44100},{48000,96000},{96000,44100},{96000,48000},{96000,8000},{192000,8000},{192000,44100},
        {48000,192000},{11025,44101},{44101,11025},{48000,48000}};
    for (size_t i = 0; i < sizeof pairs/sizeof *pairs; i++) {
        uint32_t from = pairs[i][0], to = pairs[i][1], low = from < to ? from : to;
        uint32_t frames = from, more = (uint32_t)im_resample_frames(frames,from,to);
        int16_t *in = malloc(frames*2), *out = malloc(more*2);
        double top = 0.8*low/2, noise = 0, signal = 0;
        for (uint32_t n = 0; n < frames; n++) in[n] = (int16_t)lrint(32000*sweep((double)n/from,top,1));
        CHECK(im_resample(out,more,to,0,in,frames,from,1));
        /* Without the ends, where the sound begins and breaks off. */
        uint32_t edge = more/100+(uint32_t)(40.0*to/low);
        for (uint32_t n = edge; n < more-edge; n++) {
            double want = 32000*sweep((double)n/to,top,1);
            noise += (out[n]-want)*(out[n]-want);
            signal += want*want;
        }
        printf("%u to %u: sweep %.1f dB",from,to,db(noise,signal));
        CHECK(db(noise,signal) < -90);
        /* What lies above half of the slower rate. */
        double worst = -200;
        if (from > to) for (int tone = 0; tone < 12; tone++) {
            double f = low/2.0+((from-low)/2.0)*tone/12, left = 0;
            for (uint32_t n = 0; n < frames; n++) in[n] = (int16_t)lrint(32000*sin(2*PI*f*n/from+0.3));
            CHECK(im_resample(out,more,to,0,in,frames,from,1));
            for (uint32_t n = edge; n < more-edge; n++) left += (double)out[n]*out[n];
            double is = db(left,32000.0*32000/2*(more-2*edge));
            if (is > worst) worst = is;
        }
        if (from > to) printf(", above %.1f dB",worst);
        printf("\n");
        CHECK(worst < -90);
        free(in);
        free(out);
    }
    return 0;
}

static uint32_t seed = 7;
static uint32_t any(uint32_t below) { seed = seed*1664525u+1013904223u; return (uint32_t)(((uint64_t)seed*below)>>32); }

static int pieces(void) {
    static const uint32_t rates[] = {8000,11025,44100,44101,48000,96000,191999,192000};
    int16_t *in = malloc(3000*4), *whole = malloc(80000*4), *part = malloc(4000*4);
    for (int i = 0; i < 1000; i++) {
        uint32_t from = rates[any(8)], to = rates[any(8)], channels = 1+any(2), frames = any(3000);
        for (uint32_t k = 0; k < frames*channels; k++) in[k] = (int16_t)any(65536);
        uint32_t more = (uint32_t)im_resample_frames(frames,from,to)+200;
        int16_t *exact = malloc(frames*channels*2); /* exactly as long, for the address sanitizer */
        memcpy(exact,in,frames*channels*2);
        CHECK(more <= 80000 && im_resample(whole,more,to,0,exact,frames,from,channels));
        for (int k = 0; k < 5; k++) {
            uint32_t first = any(more), size = any(4000);
            if (size > more-first) size = more-first;
            CHECK(im_resample(part,size,to,first,exact,frames,from,channels));
            CHECK(!memcmp(part,whole+(size_t)first*channels,(size_t)size*channels*2));
        }
        free(exact);
    }
    /* It ends with the last frame that begins before its end, at any rate. */
    for (int k = 0; k < 3000; k++) in[k] = INT16_MAX;
    for (int i = 0; i < 64; i++) for (uint32_t frames = 1; frames < 3000; frames += 1499) {
        uint32_t from = rates[i/8], to = rates[i%8], end = (uint32_t)im_resample_frames(frames,from,to);
        CHECK(im_resample(part,200,to,end-1,in,frames,from,1) && part[0]);
        for (int k = 1; k < 200; k++) CHECK(!part[k]);
    }
    free(in);
    free(whole);
    free(part);
    return 0;
}

int main(int count, char **names) {
    if (count != 2) return 2;
    int failed = !strcmp(names[1],"mix") ? mix() : !strcmp(names[1],"limits") ? limits() :
                 !strcmp(names[1],"rate") ? rate() : pieces();
    if (!failed && strcmp(names[1],"mix")) printf("mix_test: OK\n");
    return failed;
}
