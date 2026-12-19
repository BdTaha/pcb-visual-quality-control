"""Package only delivery sources, evidence, models and the three reserved demo images."""
import csv
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
destination = root / 'output/PCB_Project_Delivery.zip'
files = []
for name in ['app', 'scripts', 'tests', 'docs', 'reports', 'models/exp01', 'models/exp02', 'models/damage',
             'models/board_cnn', 'models/damage_net', 'models/part_cnn', 'data/metadata/parts',
             'data/metadata/visa', '.github']:
    files.extend(p for p in (root / name).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
if (root / 'models/exp03/model.json').exists():
    files.append(root / 'models/exp03/model.json')
files += [p for p in root.iterdir() if p.is_file() and (p.suffix in {'.txt', '.toml', '.yaml', '.md'} or p.name in {'Dockerfile', '.gitignore', '.gitattributes', '.dockerignore'})]
files += list((root / 'output/pdf').glob('*.pdf')) + list((root / 'output/presentation').glob('*.pptx'))
manifest=[]
with ZipFile(destination, 'w', ZIP_DEFLATED) as archive:
    for file in sorted(set(files)):
        archive.write(file, file.relative_to(root).as_posix())
    for row in csv.DictReader((root / 'data/metadata/visa/project_split.csv').open()):
        if row['split'] != 'demo':
            continue
        filename = f"demo/{row['object']}_{row['label']}_{Path(row['image']).name}"
        archive.write(root / 'data/raw/visa' / row['image'], filename)
        manifest.append({**row, 'delivery_image':filename, 'credit':'VisA, Amazon Science, CC BY 4.0'})
        if row['mask']:
            maskname = f"demo/{row['object']}_{row['label']}_mask.png"
            archive.write(root / 'data/raw/visa' / row['mask'], maskname)
            manifest[-1]['delivery_mask'] = maskname
    archive.writestr('demo/manifest.json', json.dumps(manifest, indent=2))
    archive.writestr('demo/ATTRIBUTION.txt', 'VisA by Amazon Science, CC BY 4.0. https://github.com/amazon-science/spot-diff\nhttps://creativecommons.org/licenses/by/4.0/\nThree reserved demonstration cases; not production observations or an independent accuracy estimate.\n')
with destination.open('rb') as stream:
    fingerprint = hashlib.file_digest(stream, 'sha256').hexdigest()
(root / 'output/PCB_Project_Delivery.sha256').write_text(f'{fingerprint}  {destination.name}\n')
print(f'{destination}: {destination.stat().st_size:,} bytes, SHA256 {fingerprint}')
