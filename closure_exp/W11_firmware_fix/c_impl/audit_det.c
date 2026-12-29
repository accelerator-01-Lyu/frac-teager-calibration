/*
 * audit_det.c -- W11 B2: instrumented copy of ftq_detector.c (v9, S=1).
 * Same arithmetic bit-for-bit; adds wide-lane int32 overflow counters and the
 * output-saturation counter (all expected 0 by the Phase-A bounds).
 */
#include "ftq_fixed.h"
#include <limits.h>

extern const q15_t FTQ_W16_RE[16];
extern const q15_t FTQ_W16_IM[16];
extern const q15_t FTQ_W25_RE[25];
extern const q15_t FTQ_W25_IM[25];
extern const q15_t FTQ_W400_RE[400];
extern const q15_t FTQ_W400_IM[400];
extern const q15_t FTQ_MA_RE[400];
extern const q15_t FTQ_MA_IM[400];
extern const q15_t FTQ_M2A_RE[400];
extern const q15_t FTQ_M2A_IM[400];

struct Audit {
    long long fwd_ovf;      /* int32 overflow in forward wide lane */
    long long frac_ovf;     /* int32 overflow in frac output      */
    long long inv_ovf;      /* int32 overflow in inverse wide lane*/
    long long out_sat;      /* output psi q15 saturation          */
    long long psi_raw_max;  /* max |psi| before saturation        */
    int out_clamped;
};
struct Audit G_AUDIT;

static void chk(int stage, long long v)
{
    if (v > INT_MAX || v < INT_MIN) {
        if (stage == 0) G_AUDIT.fwd_ovf++;
        else if (stage == 1) G_AUDIT.frac_ovf++;
        else G_AUDIT.inv_ovf++;
    }
}

static void r4_16(c32_t *x, int conj, int stage)
{
    c32_t s[16];
    int m, kp, kpp, j;
    for (m = 0; m < 4; m++) {
        int32_t ar = x[m].re, ai = x[m].im;
        int32_t br = x[m + 4].re, bi = x[m + 4].im;
        int32_t cr = x[m + 8].re, ci = x[m + 8].im;
        int32_t dr = x[m + 12].re, di = x[m + 12].im;
        int32_t mbr, mbi, mdr, mdi;
        if (!conj) { mbr = bi; mbi = -br; mdr = di; mdi = -dr; }
        else       { mbr = -bi; mbi = br; mdr = -di; mdi = dr; }
        s[m + 0].re = ar + br + cr + dr;    s[m + 0].im = ai + bi + ci + di;
        s[m + 4].re = ar + mbr - cr - mdr;  s[m + 4].im = ai + mbi - ci - mdi;
        s[m + 8].re = ar - br + cr - dr;    s[m + 8].im = ai - bi + ci - di;
        s[m + 12].re = ar - mbr - cr + mdr; s[m + 12].im = ai - mbi - ci + mdi;
        chk(stage, s[m].re); chk(stage, s[m].im);
        chk(stage, s[m + 4].re); chk(stage, s[m + 4].im);
        chk(stage, s[m + 8].re); chk(stage, s[m + 8].im);
        chk(stage, s[m + 12].re); chk(stage, s[m + 12].im);
    }
    for (kp = 0; kp < 4; kp++) {
        c32_t v[4];
        for (j = 0; j < 4; j++) v[j] = s[4 * kp + j];
        for (kpp = 0; kpp < 4; kpp++) {
            int64_t acc_r = 0, acc_i = 0;
            for (j = 0; j < 4; j++) {
                int idx = (j * kp) & 15;
                int32_t tr = FTQ_W16_RE[idx];
                int32_t ti = conj ? -FTQ_W16_IM[idx] : FTQ_W16_IM[idx];
                int64_t qr = (int64_t)ftq_mul15(v[j].re, tr) - ftq_mul15(v[j].im, ti);
                int64_t qi = (int64_t)ftq_mul15(v[j].re, ti) + ftq_mul15(v[j].im, tr);
                int w = (j * kpp) & 3;
                if (w == 1) {
                    int64_t t = qr;
                    qr = conj ? -qi : qi;
                    qi = conj ? t : -t;
                } else if (w == 2) {
                    qr = -qr; qi = -qi;
                } else if (w == 3) {
                    int64_t t = qr;
                    qr = conj ? qi : -qi;
                    qi = conj ? -t : t;
                }
                acc_r += qr; acc_i += qi;
            }
            chk(stage, acc_r); chk(stage, acc_i);
            x[kp + 4 * kpp].re = (int32_t)acc_r;
            x[kp + 4 * kpp].im = (int32_t)acc_i;
        }
    }
}

static void r5_25(c32_t *x, int conj, int stage)
{
    c32_t s[25];
    int m, kp, kpp, j;
    for (m = 0; m < 5; m++) {
        c32_t v[5];
        for (j = 0; j < 5; j++) v[j] = x[m + 5 * j];
        for (kp = 0; kp < 5; kp++) {
            int64_t acc_r = 0, acc_i = 0;
            for (j = 0; j < 5; j++) {
                int idx = (5 * j * kp) % 25;
                int32_t tr = FTQ_W25_RE[idx];
                int32_t ti = conj ? -FTQ_W25_IM[idx] : FTQ_W25_IM[idx];
                acc_r += (int64_t)ftq_mul15(v[j].re, tr) - ftq_mul15(v[j].im, ti);
                acc_i += (int64_t)ftq_mul15(v[j].re, ti) + ftq_mul15(v[j].im, tr);
            }
            chk(stage, acc_r); chk(stage, acc_i);
            s[m + 5 * kp].re = (int32_t)acc_r;
            s[m + 5 * kp].im = (int32_t)acc_i;
        }
    }
    for (kp = 0; kp < 5; kp++) {
        c32_t v[5];
        for (j = 0; j < 5; j++) v[j] = s[5 * kp + j];
        for (kpp = 0; kpp < 5; kpp++) {
            int64_t acc_r = 0, acc_i = 0;
            for (j = 0; j < 5; j++) {
                int idx = (j * (kp + 5 * kpp)) % 25;
                int32_t tr = FTQ_W25_RE[idx];
                int32_t ti = conj ? -FTQ_W25_IM[idx] : FTQ_W25_IM[idx];
                acc_r += (int64_t)ftq_mul15(v[j].re, tr) - ftq_mul15(v[j].im, ti);
                acc_i += (int64_t)ftq_mul15(v[j].re, ti) + ftq_mul15(v[j].im, tr);
            }
            chk(stage, acc_r); chk(stage, acc_i);
            x[kp + 5 * kpp].re = (int32_t)acc_r;
            x[kp + 5 * kpp].im = (int32_t)acc_i;
        }
    }
}

static void fwd_mixed(const q15_t *frame, c32_t *X)
{
    c32_t y[FTQ_N_FFT];
    c32_t buf[FTQ_N2];
    int i, n1, n2, k1, k2;
    for (i = 0; i < FTQ_N_FFT; i++) { y[i].re = frame[i]; y[i].im = 0; }
    for (n1 = 0; n1 < FTQ_N1; n1++) {
        for (n2 = 0; n2 < FTQ_N2; n2++) buf[n2] = y[n1 + FTQ_N1 * n2];
        r5_25(buf, 0, 0);
        for (n2 = 0; n2 < FTQ_N2; n2++) y[n1 + FTQ_N1 * n2] = buf[n2];
    }
    for (i = 0; i < FTQ_N_FFT; i++) {
        int32_t pr = y[i].re, pi = y[i].im;
        int32_t qr = ftq_mul15(pr, FTQ_W400_RE[i]) - ftq_mul15(pi, FTQ_W400_IM[i]);
        int32_t qi = ftq_mul15(pr, FTQ_W400_IM[i]) + ftq_mul15(pi, FTQ_W400_RE[i]);
        chk(0, qr); chk(0, qi);
        y[i].re = qr; y[i].im = qi;
    }
    for (k2 = 0; k2 < FTQ_N2; k2++) {
        for (n1 = 0; n1 < FTQ_N1; n1++) buf[n1] = y[FTQ_N1 * k2 + n1];
        r4_16(buf, 0, 0);
        for (k1 = 0; k1 < FTQ_N1; k1++) X[k2 + FTQ_N2 * k1] = buf[k1];
    }
    for (i = 0; i < FTQ_N_FFT; i++) {
        int64_t v;
        v = ((int64_t)X[i].re * FTQ_NORM_MUL + FTQ_NORM_RND) >> FTQ_NORM_SHIFT;
        chk(0, v);
        X[i].re = (int32_t)v;
        v = ((int64_t)X[i].im * FTQ_NORM_MUL + FTQ_NORM_RND) >> FTQ_NORM_SHIFT;
        chk(0, v);
        X[i].im = (int32_t)v;
    }
}

static void frac(const c32_t *X, const q15_t *mre, const q15_t *mim, int E,
                 c32_t *spec)
{
    int sh = FTQ_X_SHIFT - E;
    int32_t rnd = 1 << (sh - 1);
    int i;
    for (i = 0; i < FTQ_N_FFT; i++) {
        int64_t prd_r = (int64_t)X[i].re * mre[i] - (int64_t)X[i].im * mim[i];
        int64_t prd_i = (int64_t)X[i].re * mim[i] + (int64_t)X[i].im * mre[i];
        int64_t qr = (prd_r + rnd) >> sh;
        int64_t qi = (prd_i + rnd) >> sh;
        chk(1, qr); chk(1, qi);
        spec[i].re = (int32_t)qr;
        spec[i].im = (int32_t)qi;
    }
}

static void inv_mixed(const c32_t *X, c32_t *out)
{
    c32_t g[FTQ_N_FFT];
    c32_t buf[FTQ_N2];
    int i, n1, n2, k1, k2;
    for (k2 = 0; k2 < FTQ_N2; k2++) {
        for (k1 = 0; k1 < FTQ_N1; k1++) buf[k1] = X[k2 + FTQ_N2 * k1];
        r4_16(buf, 1, 2);
        for (n1 = 0; n1 < FTQ_N1; n1++) g[FTQ_N1 * k2 + n1] = buf[n1];
    }
    for (i = 0; i < FTQ_N_FFT; i++) {
        int32_t pr = g[i].re, pi = g[i].im;
        int32_t qr = ftq_mul15(pr, FTQ_W400_RE[i]) - ftq_mul15(pi, -FTQ_W400_IM[i]);
        int32_t qi = ftq_mul15(pr, -FTQ_W400_IM[i]) + ftq_mul15(pi, FTQ_W400_RE[i]);
        chk(2, qr); chk(2, qi);
        g[i].re = qr; g[i].im = qi;
    }
    for (n1 = 0; n1 < FTQ_N1; n1++) {
        for (k2 = 0; k2 < FTQ_N2; k2++) buf[k2] = g[n1 + FTQ_N1 * k2];
        r5_25(buf, 1, 2);
        for (n2 = 0; n2 < FTQ_N2; n2++) out[n1 + FTQ_N1 * n2] = buf[n2];
    }
}

int ftq_detect_frame(const q15_t *frame, q15_t tau, q15_t *out_psi, q15_t *out_z)
{
    c32_t X[FTQ_N_FFT];
    c32_t spec[FTQ_N_FFT];
    c32_t deriv[FTQ_N_FFT];
    int32_t da[FTQ_N_FFT];
    int32_t d2a[FTQ_N_FFT];
    int64_t acc = 0;
    int32_t s1, score;
    q15_t psi;
    int32_t z;
    int i;

    fwd_mixed(frame, X);
    frac(X, FTQ_MA_RE, FTQ_MA_IM, FTQ_MA_EXP, spec);
    inv_mixed(spec, deriv);
    for (i = 0; i < FTQ_N_FFT; i++) da[i] = deriv[i].re;
    frac(X, FTQ_M2A_RE, FTQ_M2A_IM, FTQ_M2A_EXP, spec);
    inv_mixed(spec, deriv);
    for (i = 0; i < FTQ_N_FFT; i++) d2a[i] = deriv[i].re;

    for (i = FTQ_K_EDGE; i < FTQ_N_WIN - FTQ_K_EDGE; i++) {
        int64_t t1 = (int64_t)da[i] * da[i];
        int64_t t2 = (int64_t)frame[i] * d2a[i];
        acc += t1 - t2;
    }
    s1 = (int32_t)((acc + FTQ_PSI_S1_RND) >> FTQ_PSI_S1_SHIFT);
    score = (s1 + (s1 >= 0 ? FTQ_PSI_DIV_RND : -FTQ_PSI_DIV_RND)) / FTQ_PSI_DIV;
    if (score > G_AUDIT.psi_raw_max) G_AUDIT.psi_raw_max = score;
    if (-score > G_AUDIT.psi_raw_max) G_AUDIT.psi_raw_max = -score;
    psi = ftq_sat_q15(score);
    if (psi != score) { G_AUDIT.out_sat++; G_AUDIT.out_clamped = 1; }
    z = (int32_t)psi - (int32_t)FTQ_B_HAT_Q15;
    if (out_psi) *out_psi = psi;
    if (out_z) *out_z = (q15_t)z;
    return (z > (int32_t)tau) ? 1 : 0;
}
