"""Numerical contracts and monitoring denominators used by the application."""
import json
from types import SimpleNamespace

import numpy as np
import pytest
import torch
from PIL import Image
from torchvision.models import resnet18

from app.baseline import Baseline, nearest_scores, preprocess
from app.categorization import identify_and_score
from app.decision import LocalizedBaseline
from app.localization import localization_payload
from app.patchmodel import FeatureExtractor, PatchModel
from app.quality import assess_batch, summarize
from app.highres import HighResolutionExtractor, HighResolutionModel


def test_nearest_reference_matches_direct_distance():
    rng=np.random.default_rng(42)
    queries=rng.random((40,12),dtype=np.float32);references=rng.random((13,12),dtype=np.float32)
    scores,indices=nearest_scores(queries,references)
    direct=((queries[:,None]-references[None])**2).mean(axis=2)
    assert np.allclose(scores,direct.min(axis=1))
    assert np.array_equal(indices,direct.argmin(axis=1))
    with pytest.raises(ValueError):nearest_scores(queries,np.empty((0,12),dtype=np.float32))
    with pytest.raises(ValueError):nearest_scores(queries,references[:,:3])


def test_saved_reference_model_and_category_selection(tmp_path):
    image=Image.new('RGB',(32,32),'green');vector=preprocess(image,32)
    metadata={'method':'nearest_normal_rgb_mse_v1','model_version':'verification','image_size':32,'categories':{c:{'threshold':.01} for c in ('pcb1','pcb2','pcb3','pcb4')}}
    (tmp_path/'model.json').write_text(json.dumps(metadata))
    for index,category in enumerate(metadata['categories']):
        np.savez(tmp_path/f'{category}.npz',references=np.stack([vector+index*.1]),paths=np.array(['normal.png']))
    models={c:Baseline(tmp_path,c) for c in metadata['categories']}
    assert identify_and_score(image,models)['category']=='pcb1'
    assert models['pcb1'].predict(image)['anomaly_score']==0
    with pytest.raises(ValueError):identify_and_score(image,{'pcb1':models['pcb1']})
    with pytest.raises(ValueError):Baseline(tmp_path,'unknown')


def test_patch_map_contract_and_rendering(tmp_path):
    torch.set_num_threads(2)
    torch.manual_seed(42)
    torch.save(resnet18(weights=None).state_dict(),tmp_path/'backbone.pt')
    extractor=FeatureExtractor(tmp_path/'backbone.pt')
    image=Image.new('RGB',(240,180),'green')
    features=extractor.extract([image])
    assert features.shape==(1,784,64) and np.isfinite(features).all()
    np.savez(tmp_path/'pcb1.npz',mean=features[0],precision=np.broadcast_to(np.eye(64,dtype=np.float32),(784,64,64)))
    (tmp_path/'model.json').write_text(json.dumps({'model_version':'verification','categories':{'pcb1':{'threshold':1,'pixel_threshold':1}}}))
    model=PatchModel(tmp_path,'pcb1',extractor)
    prediction=model.predict(image)
    assert prediction['anomaly_score']==pytest.approx(0,abs=1e-5)
    assert not prediction['anomaly_detected']
    prediction['map'][10:16,10:16]=4
    payload=localization_payload(prediction)
    assert payload['regions'] and 0<payload['flagged_area_fraction']<1
    assert payload['heatmap_data_url'].startswith('data:image/png;base64,')
    rgb = SimpleNamespace(predict=lambda uploaded: {'anomaly_score': 4, 'threshold': 3,
                                                   'anomaly_detected': True, 'model_version': 'rgb-verification'})
    localized = LocalizedBaseline(tmp_path, 'pcb1', extractor, rgb)
    combined = localized.predict(image)
    assert combined['anomaly_score'] == 4 and combined['threshold'] == 3
    assert combined['anomaly_detected'] and np.allclose(combined['map'], 0, atol=1e-5)
    assert combined['model_version'] == 'rgb-verification+exp02-map'
    rendered = localization_payload(combined)
    assert rendered['model_version'] == 'verification'
    assert 'does not explain or determine' in rendered['notice']
    high_resolution = HighResolutionExtractor(tmp_path / 'backbone.pt')
    high_features = high_resolution.extract([image])
    assert high_features.shape == (1, 3136, 100) and np.isfinite(high_features).all()


def test_rates_alerts_and_minimum_sample_guards():
    records=[{'category':'pcb1','human_decision':decision,'anomaly_detected':flag,'model_version':'v1'} for decision,flag in [('accept',False),('reject',True),('needs_review',None),(None,False)]]
    summary=summarize(records)
    assert summary['rejection_rate']==.5 and summary['model_alert_rate']==pytest.approx(1/3)
    assert summary['pending']==1 and summary['needs_review']==1
    assert summarize([])['rejection_rate'] is None
    assert assess_batch(records,[],minimum=10,limit=.2,increase=.1)==[]
    previous=[{'category':'pcb1','human_decision':'accept','anomaly_detected':False,'model_version':'v1'}]*4
    current=[{'category':'pcb1','human_decision':'reject','anomaly_detected':True,'model_version':'v1'}]*4
    alerts=assess_batch(current,previous,minimum=2,limit=.2,increase=.1)
    assert len(alerts)==4
    changed=[{**row,'model_version':'v2'} for row in current]
    assert not any(a['kind']=='increase' and a['metric']=='model_alert_rate' for a in assess_batch(changed,previous,2,.2,.1))


def test_high_resolution_distance_and_small_defect_aggregation():
    model = HighResolutionModel.__new__(HighResolutionModel)
    model.mean = np.zeros((3136, 100), dtype=np.float32)
    model.precision = np.broadcast_to(np.eye(100, dtype=np.float32), (3136, 100, 100))
    features = np.ones((1, 3136, 100), dtype=np.float32)
    maps = model.score_features(features)
    assert maps.shape == (1, 56, 56)
    assert np.allclose(maps, 10)
    assert model.image_scores(maps)[0] == pytest.approx(10)
    # A one-patch signal must not be diluted by averaging eight unrelated patches.
    tiny = np.zeros((1, 56, 56), dtype=np.float32)
    tiny[0, 28, 28] = 12
    assert model.image_scores(tiny)[0] == 12
    assert PatchModel.image_scores(tiny)[0] == pytest.approx(1.5)
    model.category = 'pcb1'
    model.metadata = {'model_version': 'verification', 'fusion': 'maximum',
                      'categories': {'pcb1': {'patch_scale': 5, 'rgb_scale': 2}}}
    model.threshold, model.pixel_threshold = 3, 5
    model.extractor = SimpleNamespace(extract=lambda images: features)
    model.baseline = SimpleNamespace(predict=lambda image: {'anomaly_score': 8})
    prediction = model.predict(Image.new('RGB', (40, 40)))
    assert prediction['anomaly_score'] == 4 and prediction['anomaly_detected']
    model.metadata['fusion'] = 'patch_only'
    prediction = model.predict(Image.new('RGB', (40, 40)))
    assert prediction['anomaly_score'] == 2 and not prediction['anomaly_detected']
    model.threshold = 2
    assert not model.predict(Image.new('RGB', (40, 40)))['anomaly_detected']
