/* W6 debug: level-by-level forward FFT dump, mirroring ftq_fft body. */
#include <stdio.h>
#include <stdint.h>
#include "ftq_fixed.h"
#include "ftq_tables.c"

typedef struct { int16_t re; int16_t im; } c16_t;

static void ftq_bitrev(c16_t *x, int n)
{
    int j = 0, i;
    for (i = 1; i < n; i++) {
        int bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) { c16_t t = x[i]; x[i] = x[j]; x[j] = t; }
    }
}

int main(void)
{
    q15_t frame[FTQ_N_WIN];
    long idx;
    int n = 0;
    while (scanf("%ld,", &idx) == 1) {
        int i, v;
        for (i = 0; i < FTQ_N_WIN; i++) {
            if (scanf("%d,", &v) != 1) return 2;
            frame[i] = (q15_t)v;
        }
        c16_t spec[FTQ_N_FFT];
        for (i = 0; i < FTQ_N_WIN; i++) {
            q15_t w = ftq_q15_mul(frame[i], FTQ_WIN[i]);
            spec[i].re = w; spec[i].im = 0;
        }
        for (i = FTQ_N_WIN; i < FTQ_N_FFT; i++) { spec[i].re = 0; spec[i].im = 0; }
        ftq_bitrev(spec, FTQ_N_FFT);
        int len;
        for (len = 2; len <= FTQ_N_FFT; len <<= 1) {
            int half = len >> 1, step = FTQ_N_FFT / len, k, j;
 for (k = 0; k < FTQ_N_FFT; k += len) {
                for (j = 0; j < half; j++) {
                    int tw = (j * step) & (FTQ_N_FFT / 2 - 1);
                    q15_t cw = FTQ_TW_COS[tw];
                    q15_t sw = FTQ_TW_SIN[tw];
                    c16_t u = spec[k + j];
                    int32_t vr = spec[k + j + half].re, vi = spec[k + j + half].im;
                    int32_t wr = ((int32_t)cw * vr - (int32_t)sw * vi) >> 15;
                    int32_t wi = ((int32_t)cw * vi + (int32_t)sw * vr) >> 15;
                    spec[k + j].re = ftq_sat_q15((int32_t)u.re + wr);
                    spec[k + j].im = ftq_sat_q15((int32_t)u.im + wi);
                    spec[k + j + half].re = ftq_sat_q15((int32_t)u.re - wr);
                    spec[k + j + half].im = ftq_sat_q15((int32_t)u.im - wi);
                }
            }
            for (k = 0; k < FTQ_N_FFT; k++) {
                spec[k].re = (q15_t)(spec[k].re >> 1);
                spec[k].im = (q15_t)(spec[k].im >> 1);
            }
            fprintf(stderr, "level len=%d DC=%d,%d\n", len, (int)spec[0].re, (int)spec[0].im);
        }
        for (i = 0; i < FTQ_N_FFT; i++)
            printf("%d,%d\n", (int)spec[i].re, (int)spec[i].im);
        n++;
        if (n >= 1) break;
    }
    fprintf(stderr, "frames=%d\n", n);
    return 0;
}
