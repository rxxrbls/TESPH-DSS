"""Read-only release integrity checks for original baseline input payloads."""
from pathlib import Path
from hashlib import sha256
import json

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / 'publication_manifests' / 'included_files.json'
SALES = 'final_outputs/prepared_transactions.csv'
REFUNDS = 'prepared_return_refund_backend.csv'
STOCK = 'raw_data/current_stock/shopee_current_stock_raw_2026-09-09.xlsx'

class BaselineUnavailableError(ValueError):
    """The governed baseline cannot be trusted or has not been downloaded."""


def verify_payload(relative, *, root=ROOT, manifest=MANIFEST):
    """Return the path only if the recorded payload size AND SHA-256 match."""
    relative = str(relative)
    entries = json.loads(Path(manifest).read_text(encoding='utf-8'))['included']
    matches = [row for row in entries if row['path'] == relative]
    if len(matches) != 1:
        raise BaselineUnavailableError(f'No unique recorded payload identity for {relative}.')
    record = matches[0]
    path = Path(root) / relative
    try:
        with path.open('rb') as stream:
            if stream.read(64).startswith(b'version https://git-lfs.github.com/spec/v1'):
                raise BaselineUnavailableError(f'{relative} is a Git LFS pointer. Restore the original payload using Git LFS.')
            if path.stat().st_size != record['payload_size']:
                raise BaselineUnavailableError(f'{relative} has an unexpected byte size.')
            stream.seek(0)
            digest = sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
    except OSError as exc:
        raise BaselineUnavailableError(f'{relative} is unavailable.') from exc
    if digest.hexdigest() != record['payload_sha256']:
        raise BaselineUnavailableError(f'{relative} does not match the recorded SHA-256.')
    return path


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Verify governed TESPH baseline files without modifying them.')
    parser.add_argument('--all-lfs', action='store_true', help='Also check every recorded LFS payload, including archival QA files.')
    args = parser.parse_args()
    paths = [SALES, REFUNDS, STOCK]
    if args.all_lfs:
        paths = list(dict.fromkeys(paths + [r['path'] for r in json.loads(MANIFEST.read_text())['included'] if r['lfs']]))
    failures = 0
    for relative in paths:
        try:
            verify_payload(relative)
            print(f'OK: {relative}')
        except BaselineUnavailableError as exc:
            failures += 1
            print(f'BLOCKED: {exc}')
    return int(bool(failures))

if __name__ == '__main__':
    raise SystemExit(main())
