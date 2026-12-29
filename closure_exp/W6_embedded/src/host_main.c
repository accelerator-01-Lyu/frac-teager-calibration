/* W6 host anchor: drives the shipped ftq_detector.c on stdin CSV frames.
 * Protocol: one frame per line: idx,400 Q15 int16 samples.
 * stdout: idx,fire,psi_q15,z_q15,psi_acc(0 placeholder not visible here)
 * This harness links the actual shipped firmware/ftq_detector.c and
 * firmware/ftq_tables.c; it is compiled only for the host as a C-vs-Python
 * equivalence check, never shipped to the target.
 */
#include <stdio.h>
#include <stdint.h>
#include "ftq_fixed.h"

int ftq_detect_frame(const q15_t *frame, q15_t tau, q15_t *out_psi, q15_t *out_z);

int main(void)
{
    q15_t frame[FTQ_N_WIN];
    long idx;
    int nread = 0;
    while (scanf("%ld,", &idx) == 1) {
        int i, v;
        for (i = 0; i < FTQ_N_WIN; i++) {
            if (scanf("%d,", &v) != 1) return 2;
            frame[i] = (q15_t)v;
        }
        q15_t psi = 0, z = 0;
        int fire = ftq_detect_frame(frame, FTQ_TAU01_Q15, &psi, &z);
        printf("%ld,%d,%d,%d\n", idx, fire, (int)psi, (int)z);
        fflush(stdout);
        nread++;
    }
    fprintf(stderr, "frames=%d\n", nread);
    return 0;
}
