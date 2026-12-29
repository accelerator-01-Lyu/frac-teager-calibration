/* audit_det.c -- host-only instrumented copy of firmware/ftq_detector.c.
 *
 * This is a byte-level transcription of the shipped target source
 * (firmware/ftq_detector.c, sha256 43c0cdf6...), augmented ONLY with
 * saturation-event counters at the three ftq_sat_q15 stages. The pristine
 * cross-compiled firmware_Os.elf / firmware_O2.elf are untouched.
 *
 * Instrumentation stages (mapped to shipped lines):
 *   fft  : shipped L91-94 butterfly bin add/sub saturations
 *   mult : shipped L128-129 multiplier-bin product saturations
 *   out  : shipped L181 output psi saturation
 *
 * Counters reset per frame in audit_main.c; accumulators feed the G10
 * saturation bound. No floating-point appears in the detector body.
 */
#include "ftq_fixed.h"
#include <stdint.h>

extern const q15_t FTQ_WIN[FTQ_N_WIN];
extern const q15_t FTQ_TW_COS[FTQ_N_FFT / 2];
extern const q15_t FTQ_TW_SIN[FTQ_N_FFT / 2];
extern const q15_t FTQ_MA_RE[FTQ_N_FFT];
extern const q15_t FTQ_MA_IM[FTQ_N_FFT];
extern const q15_t FTQ_M2A_RE[FTQ_N_FFT];
extern const q15_t FTQ_M2A_IM[FTQ_N_FFT];

typedef struct { int16_t re; int16_t im; } c16_t;

struct Audit {
    long fft_clamp_events, mult_clamp_events, out_clamp_events;
    long fft_clamp_frames, mult_clamp_frames, out_clamp_frames;
    double fft_max_ratio, mult_max_ratio, out_max_ratio;
    long psi_raw;
    int out_clamped;
};
struct Audit G_AUDIT;

static inline q15_t audit_sat(int32_t x, int stage)
{
    double r = (double)x / 32767.0;
    if (x > 32767) {
        if (stage == 0) { G_AUDIT.fft_clamp_events++; }
        else if (stage == 1) { G_AUDIT.mult_clamp_events++; }
        else { G_AUDIT.out_clamp_events++; }
        if (r > (stage == 0 ? G_AUDIT.fft_max_ratio : stage == 1
                 ? G_AUDIT.mult_max_ratio : G_AUDIT.out_max_ratio)) {
            if (stage == 0) G_AUDIT.fft_max_ratio = r;
            else if (stage == 1) G_AUDIT.mult_max_ratio = r;
            else G_AUDIT.out_max_ratio = r;
        }
        return (q15_t)32767;
    }
    if (x < -32768) {
        if (stage == 0) { G_AUDIT.fft_clamp_events++; }
        else if (stage == 1) { G_AUDIT.mult_clamp_events++; }
        else { G_AUDIT.out_clamp_events++; }
        r = -r;
        if (r > (stage == 0 ? G_AUDIT.fft_max_ratio : stage == 1
                 ? G_AUDIT.mult_max_ratio : G_AUDIT.out_max_ratio)) {
            if (stage == 0) G_AUDIT.fft_max_ratio = r;
            else if (stage == 1) G_AUDIT.mult_max_ratio = r;
            else G_AUDIT.out_max_ratio = r;
        }
        return (q15_t)-32768;
    }
    return (q15_t)x;
}

static void audit_bitrev(c16_t *x, int n)
{
    int j = 0, i;
    for (i = 1; i < n; i++) {
        int bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) { c16_t t = x[i]; x[i] = x[j]; x[j] = t; }
    }
}

static void audit_fft(c16_t *x, int n, int inverse)
{
    int len;
    audit_bitrev(x, n);
    for (len = 2; len <= n; len <<= 1) {
        int half = len >> 1;
        int step = FTQ_N_FFT / len;
        int k;
        for (k = 0; k < n; k += len) {
            int j;
            for (j = 0; j < half; j++) {
                int tw = (j * step) & (FTQ_N_FFT / 2 - 1);
                if (inverse) tw = (-tw) & (FTQ_N_FFT / 2 - 1);
                q15_t cw = FTQ_TW_COS[tw];
                q15_t sw = inverse ? (q15_t)(-FTQ_TW_SIN[tw]) : FTQ_TW_SIN[tw];
                c16_t u = x[k + j];
                int32_t vr = (int32_t)x[k + j + half].re;
                int32_t vi = (int32_t)x[k + j + half].im;
                int32_t wr = ((int32_t)cw * vr - (int32_t)sw * vi) >> 15;
                int32_t wi = ((int32_t)cw * vi + (int32_t)sw * vr) >> 15;
                x[k + j].re         = audit_sat((int32_t)u.re + wr, 0);
                x[k + j].im         = audit_sat((int32_t)u.im + wi, 0);
                x[k + j + half].re  = audit_sat((int32_t)u.re - wr, 0);
                x[k + j + half].im  = audit_sat((int32_t)u.im - wi, 0);
            }
        }
        if (!inverse) {
            for (k = 0; k < n; k++) {
                x[k].re = (q15_t)(x[k].re >> 1);
                x[k].im = (q15_t)(x[k].im >> 1);
            }
        }
    }
}

static void audit_frac(const c16_t *spec, const q15_t *mre, const q15_t *mim,
                       int exp, q15_t *out)
{
    c16_t work[FTQ_N_FFT];
    int i;
    for (i = 0; i < FTQ_N_FFT; i++) {
        int32_t re = ((int32_t)spec[i].re * mre[i] - (int32_t)spec[i].im * mim[i]) >> 15;
        int32_t im = ((int32_t)spec[i].re * mim[i] + (int32_t)spec[i].im * mre[i]) >> 15;
        if (exp > 0) { re <<= exp; im <<= exp; }
        work[i].re = audit_sat(re, 1);
        work[i].im = audit_sat(im, 1);
    }
    audit_fft(work, FTQ_N_FFT, 1);
    for (i = 0; i < FTQ_N_FFT; i++) out[i] = work[i].re;
}

int audit_detect_frame(const q15_t *frame, q15_t tau, q15_t *out_psi,
                       q15_t *out_z)
{
    c16_t spec[FTQ_N_FFT];
    q15_t da[FTQ_N_FFT], d2a[FTQ_N_FFT];
    int k_edge = (int)(FTQ_EDGE_FRAC * FTQ_N_WIN);
    int i;
    int32_t psi_acc = 0;
    int interior = FTQ_N_WIN - 2 * k_edge;

    for (i = 0; i < FTQ_N_WIN; i++) {
        q15_t w = ftq_q15_mul(frame[i], FTQ_WIN[i]);
        spec[i].re = w; spec[i].im = 0;
    }
    for (i = FTQ_N_WIN; i < FTQ_N_FFT; i++) { spec[i].re = 0; spec[i].im = 0; }

    audit_fft(spec, FTQ_N_FFT, 0);
    audit_frac(spec, FTQ_MA_RE, FTQ_MA_IM, FTQ_MA_EXP, da);
    audit_frac(spec, FTQ_M2A_RE, FTQ_M2A_IM, FTQ_M2A_EXP, d2a);

    for (i = k_edge; i < FTQ_N_WIN - k_edge; i++) {
        int32_t da_q30 = (int32_t)da[i] * da[i];
        int32_t xd2a_q30 = (int32_t)frame[i] * d2a[i];
        psi_acc += (da_q30 - xd2a_q30) >> 15;
    }
    G_AUDIT.psi_raw = psi_acc / interior;
    q15_t psi = audit_sat(G_AUDIT.psi_raw, 2);
    G_AUDIT.out_clamped = (psi != (q15_t)G_AUDIT.psi_raw) ? 1 : 0;
    int32_t z = (int32_t)psi - (int32_t)FTQ_B_HAT_Q15;
    if (out_psi) *out_psi = psi;
    if (out_z) *out_z = (q15_t)z;
    return (z > (int32_t)tau) ? 1 : 0;
}
