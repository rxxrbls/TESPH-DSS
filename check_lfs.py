"""Check which final_outputs CSVs are LFS pointers vs real files."""
import os

for f in sorted(os.listdir('final_outputs')):
    if f.endswith('.csv'):
        path = f'final_outputs/{f}'
        size = os.path.getsize(path)
        with open(path, 'r', encoding='utf-8', errors='replace') as fh:
            first_line = fh.readline().strip()
        is_lfs = 'git-lfs' in first_line
        print(f'{f}: {"LFS POINTER" if is_lfs else "REAL FILE"} ({size:,} bytes)')
