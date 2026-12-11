"""Illustrate frozen final-test predictions without tuning or changing the model."""
import base64
import csv
import io
import json
from pathlib import Path

import torch
from PIL import Image, ImageDraw

from app.localization import localization_payload
from app.patchmodel import FeatureExtractor
from app.baseline import Baseline
from app.decision import LocalizedBaseline

root = Path(__file__).resolve().parents[1]
torch.set_num_threads(4)
extractor = FeatureExtractor(root / 'models/exp02/backbone.pt')
manifest = {r['image']: r for r in csv.DictReader((root / 'data/metadata/visa/project_split.csv').open())}
records = [r for r in csv.DictReader((root / 'reports/final_predictions.csv').open()) if r['model'] == 'exp01']
canvas = Image.new('RGB', (1024, 4 * 285), 'white')
draw = ImageDraw.Draw(canvas)
examples = []
for index, (title, actual, flagged) in enumerate([('False negative', '1', '0'), ('False positive', '0', '1'),
                                               ('True positive', '1', '1'), ('True negative', '0', '0')]):
    row = next(r for r in records if r['actual'] == actual and r['flagged'] == flagged)
    source = manifest[row['image']]
    image = Image.open(root / 'data/raw/visa' / row['image']).convert('RGB')
    prediction = LocalizedBaseline(root / 'models/exp02', row['category'], extractor,
                                   Baseline(root / 'models/exp01', row['category'])).predict(image)
    maps = localization_payload(prediction)
    normal = image.resize((224,224))
    mask = Image.open(root / 'data/raw/visa' / source['mask']).convert('L').point(lambda x: 255 if x > 0 else 0).convert('RGB').resize((224,224), Image.Resampling.NEAREST) if source['mask'] else Image.new('RGB',(224,224))
    heat = Image.open(io.BytesIO(base64.b64decode(maps['heatmap_data_url'].split(',')[1])))
    overlay = Image.open(io.BytesIO(base64.b64decode(maps['overlay_data_url'].split(',')[1])))
    y = index * 285
    draw.text((10,y+4), f"{title} | {row['category']} | score/threshold={float(row['relative_score']):.3f} | {row['image']}", fill='black')
    for column, (picture,label) in enumerate([(normal,'Image'),(mask,'VisA mask'),(heat,'Score map'),(Image.alpha_composite(normal.convert('RGBA'),overlay),'Threshold overlay')]):
        canvas.paste(picture.convert('RGB'), (column*256+10,y+25))
        draw.text((column*256+10,y+254),label,fill='black')
    examples.append({'kind':title, **row, 'selection':'First matching record in fixed final-predictions order; illustrative, not representative sampling.'})
canvas.save(root / 'reports/error_examples.png')
(root / 'reports/error_examples.json').write_text(json.dumps({'examples':examples,'image_decisions':'Frozen EXP01; same decisions as deployed version 1.1',
                                                           'credit':'VisA, Amazon Science, CC BY 4.0; separate visualization maps from frozen EXP02'},indent=2))
print('Saved four deterministic error-analysis examples.')
