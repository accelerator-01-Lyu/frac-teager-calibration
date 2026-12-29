/*
 * audit_main.c -- W11 B2: drive audit_det.c over binary int16 frame chunks.
 *   audit_v7.exe <out_prefix> <frames_chunk_*.bin>...
 * Writes <out_prefix>_perframe.csv (row,psi) and <out_prefix>_summary.json
 * (overflow/saturation counters). Row order = file order = frames_meta.csv.
 */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "ftq_fixed.h"

struct Audit {
    long long fwd_ovf;
    long long frac_ovf;
    long long inv_ovf;
    long long out_sat;
    long long psi_raw_max;
    int out_clamped;
};
extern struct Audit G_AUDIT;
extern int ftq_detect_frame(const q15_t *frame, q15_t tau, q15_t *out_psi,
                            q15_t *out_z);

int main(int argc, char **argv)
{
    q15_t frame[FTQ_N_WIN];
    int i, f;
    long long row = 0;
    char pfx[1024], pcsv[1152], pjson[1152];
    FILE *fc = NULL, *fj = NULL;

    if (argc < 3) {
        fprintf(stderr, "usage: audit_v7.exe <out_prefix> <chunk.bin>...\n");
        return 2;
    }
    snprintf(pfx, sizeof(pfx), "%s", argv[1]);
    snprintf(pcsv, sizeof(pcsv), "%s_perframe.csv", pfx);
    snprintf(pjson, sizeof(pjson), "%s_summary.json", pfx);
    fc = fopen(pcsv, "w");
    if (!fc) return 3;
    fprintf(fc, "row,psi\n");

    for (f = 2; f < argc; f++) {
        FILE *fb = fopen(argv[f], "rb");
        if (!fb) { fprintf(stderr, "open failed: %s\n", argv[f]); return 4; }
        for (;;) {
            size_t got = fread(frame, sizeof(q15_t), FTQ_N_WIN, fb);
            if (got < (size_t)FTQ_N_WIN) break;
            q15_t psi = 0, z = 0;
            ftq_detect_frame(frame, FTQ_TAU01_Q15, &psi, &z);
            fprintf(fc, "%lld,%d\n", row++, (int)psi);
        }
        fclose(fb);
        fprintf(stderr, "[audit] %s rows=%lld\n", argv[f], row);
    }
    fclose(fc);

    fj = fopen(pjson, "w");
    if (!fj) return 5;
    fprintf(fj, "{\n");
    fprintf(fj, "  \"frames\": %lld,\n", row);
    fprintf(fj, "  \"fwd_ovf\": %lld,\n", G_AUDIT.fwd_ovf);
    fprintf(fj, "  \"frac_ovf\": %lld,\n", G_AUDIT.frac_ovf);
    fprintf(fj, "  \"inv_ovf\": %lld,\n", G_AUDIT.inv_ovf);
    fprintf(fj, "  \"out_sat\": %lld,\n", G_AUDIT.out_sat);
    fprintf(fj, "  \"psi_raw_max\": %lld\n", G_AUDIT.psi_raw_max);
    fprintf(fj, "}\n");
    fclose(fj);
    printf("done frames=%lld fwd_ovf=%lld frac_ovf=%lld inv_ovf=%lld out_sat=%lld psi_raw_max=%lld\n",
           row, G_AUDIT.fwd_ovf, G_AUDIT.frac_ovf, G_AUDIT.inv_ovf,
           G_AUDIT.out_sat, G_AUDIT.psi_raw_max);
    return 0;
}
