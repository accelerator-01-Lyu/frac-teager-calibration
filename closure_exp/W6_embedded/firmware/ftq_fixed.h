/*
 * ftq_fixed.h -- Q15 fixed-point types, scales and calibration slots for the
 * SM-FTEO embedded detection path (T4-1, G5).
 *
 * All arithmetic in the detector is signed fixed-point: int16_t samples and
 * Q15 coefficients, int32_t accumulators. No floating-point type is used in
 * this path; the offline Python harness produces the Q15 coefficient tables
 * and calibration constants consumed here.
 *
 * Frame parameters are locked to the manuscript protocol: 25 ms window,
 * 10 ms hop, 16 kHz (see common/smfteo_core.py: FS_TARGET=16000,
 * FRAME_WIN_MS=25.0, FRAME_HOP_MS=10.0, FFT_MAX=1024; this embedded path
 * uses a 512-point FFT front-end on the 400-sample window, zero-padded).
 */
#ifndef FTQ_FIXED_H
#define FTQ_FIXED_H

#include <stdint.h>

/* ---- Frame / FFT constants ---------------------------------------------- */
#define FTQ_FS_HZ        16000
#define FTQ_WIN_MS       25
#define FTQ_HOP_MS       10
#define FTQ_N_WIN        400    /* 25 ms @ 16 kHz                       */
#define FTQ_N_FFT        512    /* zero-padded transform length          */
#define FTQ_HOP          160    /* 10 ms @ 16 kHz                       */
#define FTQ_EDGE_FRAC    0.20   /* endpoint transient trim, matches core */

/* ---- Q15 scale ---------------------------------------------------------- */
typedef int16_t q15_t;          /* signed Q15, scale 32768               */
#define FTQ_Q15_ONE      32767
#define FTQ_Q15_HALF     16384

/* Rounding Q15xQ15 -> Q15 product (int32 accumulator, no float). */
static inline q15_t ftq_q15_mul(q15_t a, q15_t b)
{
    int32_t prod = (int32_t)a * (int32_t)b;
    prod += 16384;              /* round half up                         */
    return (q15_t)(prod >> 15);
}

/* Saturate an int32 accumulator to the Q15 signed range. */
static inline q15_t ftq_sat_q15(int32_t x)
{
    if (x > 32767)  return 32767;
    if (x < -32768) return -32768;
    return (q15_t)x;
}

/*
 * Calibration slots (filled from the dev-clean / dev-noise calibration pool;
 * test data are never used to set these). Values are stored in the same Q15
 * frame-statistic scale as the offline harness. They are deployment
 * parameters, not learned weights: the detector has zero trainable
 * parameters.
 *
 *   FTQ_B_HAT_Q15  : bias estimate B(alpha_D*) subtracted from the raw
 *                     frame statistic (Z = Psi - B).
 *   FTQ_SIGMA0_Q15 : null-frame standard deviation from dev noise only.
 *   FTQ_TAU01_Q15  : threshold at the 1% target false-alarm rate.
 *   FTQ_TAU05_Q15  : threshold at the 5% target false-alarm rate.
 *
 * The numeric values are emitted by the offline calibration harness
 * (out/rev4_t41_calib.py, once that replay is run); the skeleton ships
 * neutral slots so the path compiles before the toolchain lands. Do NOT
 * substitute analytical footprint numbers here.
 */
#define FTQ_B_HAT_Q15    0
#define FTQ_SIGMA0_Q15   0
#define FTQ_TAU01_Q15    0
#define FTQ_TAU05_Q15    0

/*
 * v6 per-table block exponents (static ROM constants). The multiplier ROM
 * stores a peak-normalized Q15 mantissa; ftq_frac_deriv shifts the product
 * back by this exponent to recover the (i omega)^alpha block magnitude.
 * Emit by scratch/regen_tables_v6.py from core._multiplier peaks.
 */
#define FTQ_MA_EXP       4
#define FTQ_M2A_EXP      6

#endif /* FTQ_FIXED_H */
