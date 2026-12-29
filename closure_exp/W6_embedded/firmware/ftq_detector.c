/*
 * ftq_detector.c -- minimal compilable Q15 fixed-point detection path for
 * the SM-FTEO embedded implementation (T4-1, G5).
 *
 * Pipeline (mirrors common/smfteo_core.py: psi_alpha):
 *   1. Windowed 400-sample frame, zero-padded to 512.
 *   2. Fixed-point radix-2 FFT front-end.
 *   3. Fractional-order multiplier M_alpha = (i omega)^alpha (principal
 *      branch, DC bin zero for alpha > 0) and M_{2alpha}; two inverse
 *      transforms give D^alpha x and D^{2alpha} x.
 *   4. Frame statistic Psi = mean over the interior samples of
 *      (D^alpha x)^2 - x * D^{2alpha} x.
 *   5. Bias correction Z = Psi - B_hat; threshold decision Z > tau.
 *
 * All samples are int16 Q15; accumulators are int32. The offline Python
 * harness generates the Q15 coefficient tables (ftq_tables.c) and the
 * calibration slots in ftq_fixed.h. No floating-point arithmetic appears in
 * this translation unit.
 *
 * NOTE: This file is the cross-compiled target source. Footprint numbers
 * (.text/.data/.bss) are NOT filled here; they are produced by
 * arm-none-eabi-size -A after the arm-none-eabi toolchain is available.
 */

#include "ftq_fixed.h"

/* ---- Tables generated offline by out/rev4_t41_make_tables.py ------------ */
extern const q15_t FTQ_WIN[FTQ_N_WIN];        /* Hann, Q15                */
extern const q15_t FTQ_TW_COS[FTQ_N_FFT / 2]; /* twiddle cos, Q15         */
extern const q15_t FTQ_TW_SIN[FTQ_N_FFT / 2]; /* twiddle sin, Q15         */
/* M_alpha and M_{2alpha} multiplier bins, Q15 real/imag, length FTQ_N_FFT. */
extern const q15_t FTQ_MA_RE[FTQ_N_FFT];
extern const q15_t FTQ_MA_IM[FTQ_N_FFT];
extern const q15_t FTQ_M2A_RE[FTQ_N_FFT];
extern const q15_t FTQ_M2A_IM[FTQ_N_FFT];

/* Complex fixed-point bin: real/imag as Q15, int32 working copy. */
typedef struct { int16_t re; int16_t im; } c16_t;

/* ------------------------------------------------------------------------- */
/* Bit-reversal permutation for the radix-2 DIT FFT.                         */
/* ------------------------------------------------------------------------- */
static void ftq_bitrev(c16_t *x, int n)
{
    int j = 0;
    int i;
    for (i = 1; i < n; i++) {
        int bit = n >> 1;
        for (; j & bit; bit >>= 1) {
            j ^= bit;
        }
        j ^= bit;
        if (i < j) {
            c16_t t = x[i]; x[i] = x[j]; x[j] = t;
        }
    }
}

/*
 * Fixed-point radix-2 DIT FFT. in/out bins carry Q15 re/imag; butterfly
 * products use int32 accumulators with Q15 twiddles. Forward transform
 * (sign of imaginary part matches numpy FFT convention used by the harness).
 *
 * v6: standard Q15 headroom -- one 1/2 right-shift after every butterfly
 * level, both forward and inverse. The inverse final 1/n scaling is reduced
 * by one level so the inverse transform still nets 1/512 (no net gain/loss
 * in the DFT/IDFT pair).
 */
static void ftq_fft(c16_t *x, int n, int inverse)
{
    int len;
    ftq_bitrev(x, n);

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
                /* v * twiddle in Q15, int32 accumulation. */
                int32_t wr = ((int32_t)cw * vr - (int32_t)sw * vi) >> 15;
                int32_t wi = ((int32_t)cw * vi + (int32_t)sw * vr) >> 15;
                x[k + j].re     = ftq_sat_q15((int32_t)u.re + wr);
                x[k + j].im     = ftq_sat_q15((int32_t)u.im + wi);
                x[k + j + half].re = ftq_sat_q15((int32_t)u.re - wr);
                x[k + j + half].im = ftq_sat_q15((int32_t)u.im - wi);
            }
        }
        /* v6 headroom: one 1/2 right-shift after every forward level. The
         * 1/n factor of the pair is carried here, so the inverse is the
         * unscaled IDFT (no final >> sh), keeping the DFT/IDFT pair neutral. */
        if (!inverse) {
            for (k = 0; k < n; k++) {
                x[k].re = (q15_t)(x[k].re >> 1);
                x[k].im = (q15_t)(x[k].im >> 1);
            }
        }
    }
    /* inverse: unscaled IDFT (the 1/512 factor lives in the forward headroom). */
}

/*
 * Apply a multiplier table to the FFT bins and inverse-transform, producing
 * the fractional-derivative time series d_alpha x (Q15).
 *
 * v6: the table stores a peak-normalized mantissa with a static block
 * exponent `exp`; after the Q15 product the result is left-shifted by exp to
 * restore the multiplier magnitude (block exponent recovered on-device).
 */
static void ftq_frac_deriv(const c16_t *spec, const q15_t *mre,
                           const q15_t *mim, int exp, q15_t *out)
{
    c16_t work[FTQ_N_FFT];
    int i;
    for (i = 0; i < FTQ_N_FFT; i++) {
        int32_t re = ((int32_t)spec[i].re * mre[i] - (int32_t)spec[i].im * mim[i]) >> 15;
        int32_t im = ((int32_t)spec[i].re * mim[i] + (int32_t)spec[i].im * mre[i]) >> 15;
        /* recover per-table block magnitude on the Q15 product lane */
        if (exp > 0) { re <<= exp; im <<= exp; }
        work[i].re = ftq_sat_q15(re);
        work[i].im = ftq_sat_q15(im);
    }
    ftq_fft(work, FTQ_N_FFT, 1);
    for (i = 0; i < FTQ_N_FFT; i++) {
        out[i] = work[i].re;
    }
}

/*
 * Score one frame.
 *   frame : FTQ_N_WIN Q15 samples, normalized to [-1, 1).
 *   tau   : threshold slot (FTQ_TAU01_Q15 or FTQ_TAU05_Q15).
 * Returns 1 if speech-presence decision fires, 0 otherwise.
 * The raw frame statistic and Z are exposed through out params for the
 * host smoke harness; the target call site ignores them.
 */
int ftq_detect_frame(const q15_t *frame, q15_t tau,
                     q15_t *out_psi, q15_t *out_z)
{
    c16_t spec[FTQ_N_FFT];
    q15_t da[FTQ_N_FFT];
    q15_t d2a[FTQ_N_FFT];
    int k_edge = (int)(FTQ_EDGE_FRAC * FTQ_N_WIN);
    int i;
    int32_t psi_acc = 0;
    int interior = FTQ_N_WIN - 2 * k_edge;

    /* 1. Windowed, zero-padded frame. */
    for (i = 0; i < FTQ_N_WIN; i++) {
        q15_t w = ftq_q15_mul(frame[i], FTQ_WIN[i]);
        spec[i].re = w;
        spec[i].im = 0;
    }
    for (i = FTQ_N_WIN; i < FTQ_N_FFT; i++) {
        spec[i].re = 0;
        spec[i].im = 0;
    }

    /* 2. Forward FFT. */
    ftq_fft(spec, FTQ_N_FFT, 0);

    /* 3. Two fractional-derivative paths. */
    ftq_frac_deriv(spec, FTQ_MA_RE, FTQ_MA_IM, FTQ_MA_EXP, da);
    ftq_frac_deriv(spec, FTQ_M2A_RE, FTQ_M2A_IM, FTQ_M2A_EXP, d2a);

    /* 4. Interior instantaneous statistic (Q30 product, int32 sum). */
    for (i = k_edge; i < FTQ_N_WIN - k_edge; i++) {
        int32_t da_q30  = (int32_t)da[i] * da[i];
        int32_t xd2a_q30 = (int32_t)frame[i] * d2a[i];
        psi_acc += (da_q30 - xd2a_q30) >> 15;   /* back toward Q15 scale  */
    }
    {
        q15_t psi = ftq_sat_q15(psi_acc / interior);
        int32_t z = (int32_t)psi - (int32_t)FTQ_B_HAT_Q15;
        if (out_psi) *out_psi = psi;
        if (out_z)   *out_z = (q15_t)z;
        return (z > (int32_t)tau) ? 1 : 0;
    }
}

/*
 * Host smoke harness: compile with -D FTQ_HOST_TEST to link a main() that
 * feeds a stored frame and prints the decision. The cross-compiled target
 * build does not link this main().
 */
#ifdef FTQ_HOST_TEST
#include <stdio.h>
int main(void)
{
    q15_t frame[FTQ_N_WIN];
    q15_t psi = 0, z = 0;
    int i;
    for (i = 0; i < FTQ_N_WIN; i++) { frame[i] = 0; }
    int fire = ftq_detect_frame(frame, FTQ_TAU01_Q15, &psi, &z);
    printf("host smoke: fire=%d psi=%d z=%d\n", fire, (int)psi, (int)z);
    return 0;
}
#endif
