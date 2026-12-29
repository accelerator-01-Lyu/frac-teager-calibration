/*
 * ftq_fixed.h -- W11 B1/B2 v9: 400-point mixed-radix 16x25 detector.
 * Q15 I/O, wide int32 datapath (no float). Mirrors scripts/q15replica_v7.py.
 */
#ifndef FTQ_FIXED_H
#define FTQ_FIXED_H

#include <stdint.h>

/* ---- Frame / transform constants ---------------------------------------- */
#define FTQ_FS_HZ        16000
#define FTQ_N_WIN        400
#define FTQ_N1           16     /* radix-4 side */
#define FTQ_N2           25     /* radix-5 side */
#define FTQ_N_FFT        400
#define FTQ_EDGE_FRAC    0.20
#define FTQ_K_EDGE       80
#define FTQ_INTERIOR     240

/* ---- Q15 scale ---------------------------------------------------------- */
typedef int16_t q15_t;
#define FTQ_Q15_MAX      32767
#define FTQ_Q15_MIN      (-32768)

/* Block exponents of the multiplier mantissas (m/2^exp, Q15) -- emitted by
 * gen_tables_v7.py; frac applies prod >> (23 - exp) in the wide lane. */
#define FTQ_MA_EXP       4
#define FTQ_M2A_EXP      6

/* Fine spectrum scale: X' = DFT(q_val)/400 * 2^30 via (v*83886 + 512) >> 10
 * (83886/1024 = 2^30/(32768*400), err 1.5e-6; 64-bit product; <= 1.07e9) */
#define FTQ_X_SHIFT      30
#define FTQ_NORM_MUL     83886
#define FTQ_NORM_SHIFT   10
#define FTQ_NORM_RND     512

/* psi accumulator scale: acc = 15 * 2^30 * psi_float; score = psi_float*2048
 *   s1 = (acc + 2^18) >> 19 ; score = (s1 +- 7) / 15                     */
#define FTQ_PSI_S1_SHIFT 19
#define FTQ_PSI_S1_RND   (1 << 18)
#define FTQ_PSI_DIV      15
#define FTQ_PSI_DIV_RND  7

/* Calibration slots (deployment constants; neutral here) */
#define FTQ_B_HAT_Q15    0
#define FTQ_SIGMA0_Q15   0
#define FTQ_TAU01_Q15    0
#define FTQ_TAU05_Q15    0

typedef struct { int32_t re; int32_t im; } c32_t;

static inline q15_t ftq_sat_q15(int32_t x)
{
    if (x > FTQ_Q15_MAX) return (q15_t)FTQ_Q15_MAX;
    if (x < FTQ_Q15_MIN) return (q15_t)FTQ_Q15_MIN;
    return (q15_t)x;
}

/* (a*b + 16384) >> 15 with a 64-bit product (wide stages) */
static inline int32_t ftq_mul15(int32_t a, int32_t b)
{
    return (int32_t)(((int64_t)a * b + 16384) >> 15);
}

#endif /* FTQ_FIXED_H */
