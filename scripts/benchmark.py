"""Measure sequential HTTP latency on normal validation images, never final-test data."""
import csv
import json
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
import numpy as np


def main():
    root = Path(__file__).resolve().parents[1]
    rows = [r for r in csv.DictReader((root / 'data/metadata/visa/project_split.csv').open())
            if r['split'] == 'validation'][:100]
    with httpx.Client(base_url='http://localhost:8000', timeout=60) as client:
        health = client.get('/api/health').raise_for_status().json()
        batch = client.post('/api/batches', json={'name': 'Benchmark simulation ' + datetime.now(timezone.utc).isoformat()}).raise_for_status().json()
        timings, server = [], []
        for index, row in enumerate(rows[:5] + rows):
            payload = (root / 'data/raw/visa' / row['image']).read_bytes()
            start = time.perf_counter()
            response = client.post('/api/inspect', files={'file': ('validation.jpg', payload, 'image/jpeg')},
                                   data={'batch_id': batch['batch_id']}).raise_for_status().json()
            elapsed = (time.perf_counter() - start) * 1000
            assert response['status'] == 'patch_model' and response['localization']
            if index >= 5:
                timings.append(elapsed)
                server.append(response['elapsed_ms'])
        report = {'created_utc': datetime.now(timezone.utc).isoformat(), 'host': platform.platform(),
                  'protocol': 'Docker localhost; 5 warmups then 100 sequential normal-validation requests; auto category; persisted results; concurrency 1',
                  'health': health, 'requests': len(timings), 'batch_id': batch['batch_id'],
                  'http_p50_ms': float(np.percentile(timings, 50)), 'http_p95_ms': float(np.percentile(timings, 95)),
                  'http_max_ms': max(timings), 'requests_per_second': 1000 / float(np.mean(timings)),
                  'server_p95_ms': float(np.percentile(server, 95)), 'http_samples_ms': timings,
                  'p95_target_ms': 2000, 'p95_target_met': bool(np.percentile(timings, 95) < 2000),
                  'limitation': 'Single local host; no camera, concurrent load, cold-start or second-machine claim.'}
        (root / 'reports/performance.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps({k:v for k,v in report.items() if k != 'http_samples_ms'}, indent=2))


if __name__ == '__main__':
    main()
