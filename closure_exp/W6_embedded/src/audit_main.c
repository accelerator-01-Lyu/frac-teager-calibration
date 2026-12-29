/* audit_main.c -- host batch driver for audit_det.c.
 *
 * Reads Q15 frames from binary chunks (int16 LE, N x FTQ_N_WIN), runs the
 * instrumented detector, accumulates per-stage saturation statistics and
 * writes a per-frame CSV plus a summary JSON.
 *
 * Usage: audit_main <summary.json> <perframe.csv> <chunk0.bin> [chunk1.bin ...]
 * Evidence tags: clamp events / max ratios are EXECUTED on the host compile
 * of the shipped detector source; no on-device meter reading.
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <math.h>
#include "ftq_fixed.h"

struct Audit {
    long fft_clamp_events, mult_clamp_events, out_clamp_events;
    long fft_clamp_frames, mult_clamp_frames, out_clamp_frames;
    double fft_max_ratio, mult_max_ratio, out_max_ratio;
    long psi_raw;
    int out_clamped;
};
extern struct Audit G_AUDIT;

int audit_detect_frame(const q15_t *frame, q15_t tau, q15_t *out_psi, q15_t *out_z);

static void reset_frame(void)
{
    G_AUDIT.fft_clamp_events = G_AUDIT.mult_clamp_events = G_AUDIT.out_clamp_events = 0;
    G_AUDIT.psi_raw = 0; G_AUDIT.out_clamped = 0;
}

int main(int argc, char **argv)
{
    if (argc < 4) { fprintf(stderr, "usage: %s summary.json perframe.csv chunks...\n", argv[0]); return 2; }
    const char *summary_path = argv[1];
    const char *csv_path = argv[2];

    FILE *csv = fopen(csv_path, "w");
    if (!csv) { perror("csv"); return 3; }
    fprintf(csv, "row,psi,z,fire,psi_raw,fft_clamp,mult_clamp,out_clamp\n");

    long n_frames = 0;
    long fft_ev = 0, mult_ev = 0, out_ev = 0;
    long fft_fr = 0, mult_fr = 0, out_fr = 0;
    double fft_max = 0, mult_max = 0, out_max = 0;
    long disagree = 0;
    long psi_min = 1 << 30, psi_max = -(1 << 30);

    for (int a = 3; a < argc; a++) {
        FILE *fp = fopen(argv[a], "rb");
        if (!fp) { fprintf(stderr, "skip %s\n", argv[a]); continue; }
        fseek(fp, 0, SEEK_END);
        long sz = ftell(fp);
        fseek(fp, 0, SEEK_SET);
        long n = sz / (FTQ_N_WIN * (int)sizeof(int16_t));
        q15_t *frame = malloc(FTQ_N_WIN * sizeof(q15_t));
        for (long f = 0; f < n; f++) {
            if (fread(frame, sizeof(q15_t), FTQ_N_WIN, fp) != FTQ_N_WIN) break;
            reset_frame();
            q15_t psi = 0, z = 0;
            int fire = audit_detect_frame(frame, FTQ_TAU01_Q15, &psi, &z);
            int fire_raw = (G_AUDIT.psi_raw > (int32_t)FTQ_TAU01_Q15) ? 1 : 0;
            if (fire != fire_raw) disagree++;

            int fc = (G_AUDIT.fft_clamp_events > 0);
            int mc = (G_AUDIT.mult_clamp_events > 0);
            int oc = G_AUDIT.out_clamped;
            fft_ev += G_AUDIT.fft_clamp_events;
            mult_ev += G_AUDIT.mult_clamp_events;
            out_ev += G_AUDIT.out_clamp_events;
            fft_fr += fc; mult_fr += mc; out_fr += oc;
            if (G_AUDIT.fft_max_ratio > fft_max) fft_max = G_AUDIT.fft_max_ratio;
            if (G_AUDIT.mult_max_ratio > mult_max) mult_max = G_AUDIT.mult_max_ratio;
            if (G_AUDIT.out_max_ratio > out_max) out_max = G_AUDIT.out_max_ratio;
            if (psi < psi_min) psi_min = psi;
            if (psi > psi_max) psi_max = psi;

            fprintf(csv, "%ld,%d,%d,%d,%ld,%d,%d,%d\n", n_frames, (int)psi,
                    (int)z, fire, G_AUDIT.psi_raw, fc, mc, oc);
            n_frames++;
        }
        free(frame);
        fclose(fp);
        fprintf(stderr, "chunk %s frames=%ld total=%ld\n", argv[a], n, n_frames);
    }
    fclose(csv);

    FILE *js = fopen(summary_path, "w");
    if (!js) { perror("summary"); return 4; }
    fprintf(js,
        "{\n"
        "  \"n_frames\": %ld,\n"
        "  \"fft_clamp_events\": %ld,\n"
        "  \"mult_clamp_events\": %ld,\n"
        "  \"out_clamp_events\": %ld,\n"
        "  \"fft_clamp_frames\": %ld,\n"
        "  \"mult_clamp_frames\": %ld,\n"
        "  \"out_clamp_frames\": %ld,\n"
        "  \"fft_max_ratio\": %.6f,\n"
        "  \"mult_max_ratio\": %.6f,\n"
        "  \"out_max_ratio\": %.6f,\n"
        "  \"psi_min\": %ld,\n"
        "  \"psi_max\": %ld,\n"
        "  \"decision_disagree_sat_vs_nosat\": %ld,\n"
        "  \"b_hat_slot_q15\": %d,\n"
        "  \"tau_slot_q15\": %d\n"
        "}\n",
        n_frames, fft_ev, mult_ev, out_ev, fft_fr, mult_fr, out_fr,
        fft_max, mult_max, out_max, psi_min, psi_max, disagree,
        FTQ_B_HAT_Q15, FTQ_TAU01_Q15);
    fclose(js);
    fprintf(stderr, "done frames=%ld fft_ev=%ld mult_ev=%ld out_ev=%ld\n",
            n_frames, fft_ev, mult_ev, out_ev);
    return 0;
}
