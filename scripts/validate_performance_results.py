"""Cross-check report artifacts, extracted metrics and original-source integrity."""
import csv
import hashlib
import json
import math
import re
import sys
import zipfile
from pathlib import Path


def validate(run):
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((run / 'manifest.json').read_text())
    errors = []
    def check(condition, message):
        if not condition:
            errors.append(message)
    for source, expected in manifest['sources'].items():
        check(hashlib.sha256((root / source).read_bytes()).hexdigest() == expected,
              f'Original source changed: {source}')
    status_file = run / 'summary' / 'run_status.csv'
    if status_file.exists():
        statuses = list(csv.DictReader(status_file.open()))
        check(len(statuses) == len(manifest['architectures']), 'Incomplete run-status rows')
        for status in statuses:
            check(status.get('state') == 'success', f"{status.get('architecture')}: final flow state is not success")
    else:
        check(False, 'Missing run_status.csv')
    base_reports = ['utilization', 'utilization_hierarchical', 'timing_summary',
                    'critical_path', 'top_10_timing_paths', 'clocks', 'check_timing',
                    'methodology', 'power', 'drc']
    stages = ['synthesis', 'implementation'] if manifest['mode'] == 'implementation' else ['synthesis']
    for stage in stages:
        path = run / 'summary' / f'{stage}_summary.csv'
        records = {r['architecture']: r for r in csv.DictReader(path.open())} if path.exists() else {}
        for arch in manifest['architectures']:
            out = run / arch / 'default'
            row = records.get(arch, {})
            check(bool(row), f'{arch}: missing {stage} summary')
            files = base_reports + (['route_status', 'clock_utilization', 'control_sets'] if stage == 'implementation' else [])
            for name in files:
                file = out / stage / f'{name}.rpt'
                check(file.exists() and file.stat().st_size > 0, f'{arch}: missing/empty {stage}/{name}.rpt')
            utilization = out / stage / 'utilization.rpt'
            if utilization.exists():
                check(manifest['part'] in utilization.read_text(), f'{arch}: {stage} wrong FPGA part')
            clocks = out / stage / 'clocks.rpt'
            if clocks.exists():
                clock = re.search(r'^sys_clk\s+([\d.]+)\s+', clocks.read_text(), re.M)
                check(clock is not None and math.isclose(float(clock.group(1)), manifest['clock_period_ns'], abs_tol=.001),
                      f'{arch}: {stage} missing/incorrect sys_clk constraint')
            checkpoint_names = ['placed', 'routed'] if stage == 'implementation' else ['synthesized']
            for name in checkpoint_names:
                cp = out / 'checkpoints' / f'{name}.dcp'
                check(cp.exists() and zipfile.is_zipfile(cp), f'{arch}: invalid/missing {name}.dcp')
            critical = out / stage / 'critical_path.rpt'
            if critical.exists() and row:
                text = critical.read_text()
                for field, pattern in [('same_clock_setup_slack_ns', r'Slack \([^)]*\)\s*:\s*([-\d.]+)ns'),
                                       ('critical_data_path_delay_ns', r'Data Path Delay:\s*([-\d.]+)ns')]:
                    match = re.search(pattern, text)
                    check(match is not None and row.get(field, 'N/A') != 'N/A' and
                          math.isclose(float(match.group(1)), float(row[field]), abs_tol=.001),
                          f'{arch}: {stage} {field} disagrees with critical-path report')
                try:
                    minimum = manifest['clock_period_ns'] - float(row['same_clock_setup_slack_ns'])
                    check(math.isclose(float(row['estimated_Fmax_MHz']), 1000 / minimum, rel_tol=1e-9),
                          f'{arch}: {stage} Fmax calculation mismatch')
                    check(float(row['physical_io_buffers']) == 0, f'{arch}: physical I/O buffers inserted')
                except (ValueError, KeyError, ZeroDivisionError):
                    check(False, f'{arch}: unavailable timing/buffer metrics')
            if stage == 'implementation':
                route = out / stage / 'route_status.rpt'
                if route.exists():
                    text = route.read_text()
                    def count(label):
                        found = re.search(re.escape(label) + r'[. ]*:\s*(\d+)', text)
                        return int(found.group(1)) if found else None
                    check(count('# of nets with routing errors') == 0, f'{arch}: routing errors/missing status')
                    routable = count('# of routable nets')
                    check(routable is not None and routable == count('# of fully routed nets'),
                          f'{arch}: incomplete internal routing')
    if '--skip-simulation' not in manifest['command']:
        for arch in manifest['architectures']:
            file = run / arch / 'default' / 'simulation' / 'cycles.json'
            check(file.exists(), f'{arch}: simulation measurements missing')
            if not file.exists():
                continue
            rows = json.loads(file.read_text())
            valid = [r for r in rows if r['operation'] == 'valid']
            field = 'matrix_size' if arch == 'matrix_multiplier' else 'runtime_operand_width'
            expected = {3, 5, 7} if arch == 'matrix_multiplier' else {8, 16, 32, 64, 128}
            check({r[field] for r in valid} == expected, f'{arch}: incomplete runtime-mode coverage')
            check(all(r['execution_cycles'] > 0 and r.get('initiation_interval_cycles', 0) > 0 for r in valid),
                  f'{arch}: missing measured latency/initiation interval')
    result = {'passed': not errors, 'errors': errors, 'architectures': manifest['architectures'],
              'note': 'Artifact and extraction validation; successful routing does not imply timing closure. Boundary ports remain implicit OOC ports.'}
    destination = run / 'summary' / 'validation.json'
    destination.write_text(json.dumps(result, indent=2) + '\n')
    latest = root / 'reports' / 'summary'
    if (latest / 'latest_run.txt').exists() and (latest / 'latest_run.txt').read_text().strip() == str(run):
        (latest / 'validation.json').write_text(destination.read_text())
    print(json.dumps(result, indent=2))
    return not errors


if __name__ == '__main__':
    sys.exit(0 if validate(Path(sys.argv[1]).resolve()) else 1)
