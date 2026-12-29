# -*- coding: utf-8 -*-
"""One contamination level of the W9 G4 sweep (paired design on shared pools).

Usage:
  python run_level.py --pools pools.npz --contam 0.001 --contam-seed 2026122822 --out part.json
"""
import argparse, json, os, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w9_common as C
import smfteo_shared as S


def block(z, tau01, tau05):
    far01 = float((z > tau01).mean())
    far05 = float((z > tau05).mean())
    k01 = int((z > tau01).sum()); k05 = int((z > tau05).sum())
    lo1, hi1 = C.wilson(k01, len(z))
    lo5, hi5 = C.wilson(k05, len(z))
    return {'far01': far01, 'far01_lo': lo1, 'far01_hi': hi1,
            'far05': far05, 'far05_lo': lo5, 'far05_hi': hi5,
            'alarms01': k01, 'alarms05': k05, 'n': len(z)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pools', required=True)
    ap.add_argument('--contam', type=float, required=True)
    ap.add_argument('--contam-seed', type=int, default=2026122822)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()

    t0 = time.time()
    op01 = S.op_point(beta=0.01)
    op05 = S.op_point(beta=0.05)

    pools = np.load(args.pools)
    clean_null = pools['null']
    h1 = pools['h1']
    meta_path = os.path.splitext(args.pools)[0] + "_meta.json"
    meta = json.loads(open(meta_path, encoding='utf-8').read())

    # in-world gaussian thresholds from the shared clean pool
    z_ref = S.z_scores(clean_null)
    b_ref = float(z_ref.mean())
    s_ref = float(z_ref.std(ddof=1))
    tau01_ref = b_ref + 2.3263478740408408 * s_ref
    tau05_ref = b_ref + 1.6448536269514722 * s_ref

    null = clean_null.copy()
    k = int(round(args.contam * clean_null.shape[0]))
    contam_rng = np.random.default_rng(args.contam_seed)
    if k > 0:
        pos = contam_rng.choice(clean_null.shape[0], size=k, replace=False)
        t_idx = contam_rng.choice(h1.shape[0], size=k, replace=(h1.shape[0] < k))
        null[pos] = h1[t_idx]

    z0 = S.z_scores(null)
    mu0, sd0, var0 = float(z0.mean()), float(z0.std(ddof=1)), float(z0.var(ddof=1))
    z1 = S.z_scores(h1)

    null_frozen = block(z0, op01['tau'], op05['tau'])
    null_ref = block(z0, tau01_ref, tau05_ref)

    kp01 = int((z1 > op01['tau']).sum()); kp05 = int((z1 > op05['tau']).sum())
    plo1, phi1 = C.wilson(kp01, len(z1))
    plo5, phi5 = C.wilson(kp05, len(z1))
    target = {'n_h1': int(h1.shape[0]), 'z_mean': float(z1.mean()),
              'z_sd': float(z1.std(ddof=1)), 'z_var': float(z1.var(ddof=1)),
              'pd01': float((z1 > op01['tau']).mean()), 'pd01_lo': plo1, 'pd01_hi': phi1,
              'pd05': float((z1 > op05['tau']).mean()), 'pd05_lo': plo5, 'pd05_hi': phi5,
              'alarms01': kp01, 'alarms05': kp05}

    q99 = float(np.quantile(z0, 0.99)); q95 = float(np.quantile(z0, 0.95))
    q99_ref = float(np.quantile(z_ref, 0.99)); q95_ref = float(np.quantile(z_ref, 0.95))
    drift01 = (q99 - q99_ref) / op01['sigma0']
    drift05 = (q95 - q95_ref) / op01['sigma0']

    out = {
        'contam': args.contam, 'n_null': int(clean_null.shape[0]), 'n_contam': k,
        'seeds': {'null': meta['null_seed'], 'target': meta['target_seed'],
                  'contam': args.contam_seed},
        'snr_db': C.SNR_DB, 'realized_snr_db_mean': meta['realized_snr_db_mean'],
        'op_frozen': {'alpha': op01['alpha'], 'B_hat': op01['B_hat'],
                      'sigma0': op01['sigma0'], 'tau01': op01['tau'], 'tau05': op05['tau']},
        'in_world_ref': {'B_ref': b_ref, 's_ref': s_ref, 'tau01_ref': tau01_ref,
                         'tau05_ref': tau05_ref, 'n_ref': int(clean_null.shape[0])},
        'null_frozen': null_frozen,
        'null_inworld': null_ref,
        'null_stats': {'z_mean': mu0, 'z_sd': sd0, 'z_var': var0,
                       'sd_ratio_to_sigma0': sd0 / op01['sigma0'],
                       'mean_minus_B': mu0 - op01['B_hat']},
        'target': target,
        'drift': {'tau01_emp': q99, 'tau05_emp': q95,
                  'tau01_ref_q': q99_ref, 'tau05_ref_q': q95_ref,
                  'drift01_sigma0': drift01, 'drift05_sigma0': drift05},
        'wall_s': round(time.time() - t0, 2),
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print('W9 level done c=%s n_null=%d k=%d in %.1fs' % (args.contam, clean_null.shape[0], k, time.time()-t0))


if __name__ == '__main__':
    main()
