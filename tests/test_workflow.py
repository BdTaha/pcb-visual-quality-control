"""Rubric-required API, persistence and human-action safeguards."""
import io
import sqlite3
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import main
from app.storage import InspectionStore


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", InspectionStore(tmp_path / "history.sqlite3"))
    monkeypatch.setattr(main, "MODEL_DIRECTORY", tmp_path / "missing-model")
    monkeypatch.setenv("PCB_PATCH_MODEL_DIR", str(tmp_path / "missing-patch"))
    with TestClient(main.app) as client:
        yield client


def image_bytes(size=(32, 24), fmt="PNG"):
    output = io.BytesIO()
    Image.new("RGB", size, "green").save(output, format=fmt)
    return output.getvalue()


def upload(client, **fields):
    return client.post("/api/inspect", data={"category": "pcb1", **fields},
                       files={"file": ("private-name.png", image_bytes(), "image/png")})


def test_full_persistent_review_workflow(client):
    batch = client.post("/api/batches", json={"name": "Simulated verification batch"}).json()
    assert batch["is_simulated"] is True
    inspection = upload(client, batch_id=batch["batch_id"]).json()
    assert inspection["assessment"] is None
    assert inspection["status"] == "placeholder" and inspection["defect_score"] is None
    path = f"/api/inspections/{inspection['inspection_id']}"
    assert client.get(path).json() == inspection
    for revision, decision in enumerate(("accept", "reject", "needs_review")):
        response = client.post(path + "/reviews", json={"human_decision": decision,
            "review_comment": "Operator verification", "expected_revision": revision,
            "defect_type": "scratch", "severity": "minor"})
        assert response.status_code == 200
        assert response.json()["human_decision"] == decision
        assert response.json()["decision"] == "manual_review"
        assert response.json()["defect_score"] is None
    assert client.get(path + "/reviews").json()["total"] == 3
    assert client.get(path + "/reviews?limit=1&offset=1").json()["items"][0]["revision"] == 2
    assert client.post(path + "/reviews", json={"human_decision": "accept", "expected_revision": 0}).status_code == 409
    main.store.initialize()
    assert main.store.get(inspection["inspection_id"])["review_revision"] == 3
    summary = client.get("/api/quality", params={"batch_id": batch["batch_id"]}).json()["summary"]
    assert summary["needs_review"] == 1 and summary["final_decisions"] == 0 and summary["rejection_rate"] is None


def test_history_filters_and_invalid_uploads_do_not_create_rows(client):
    first = upload(client).json()
    second = upload(client, category="pcb2").json()
    assert client.get("/api/inspections?limit=1").json()["items"][0]["inspection_id"] == second["inspection_id"]
    assert client.get("/api/inspections?category=pcb1").json()["total"] == 1
    assert client.get("/api/inspections?offset=100").json()["items"] == []
    assert client.post("/api/inspect", data={"category":"pcb1"}, files={"file":("fake.png", b"broken")}).status_code == 415
    assert client.get("/api/inspections").json()["total"] == 2
    assert client.get(f"/api/inspections/{first['inspection_id']}").status_code == 200


@pytest.mark.parametrize("content,status", [(b"",400),(b"not an image",415),(b"x"*(5*1024*1024+1),413)])
def test_upload_validation(client, content, status):
    assert client.post("/api/inspect", data={"category":"pcb1"}, files={"file":("image.png",content)}).status_code == status


@pytest.mark.parametrize("size,fmt,status", [((4001,4000),"PNG",413),((32,24),"GIF",415),((32,24),"JPEG",200)])
def test_dimensions_and_actual_format(client,size,fmt,status):
    assert client.post("/api/inspect",data={"category":"pcb1"},files={"file":("file",image_bytes(size,fmt))}).status_code==status


def test_missing_models_and_unknown_entities(client):
    assert upload(client,category="auto").status_code==503
    assert upload(client,category="bad").status_code==422
    assert upload(client,batch_id=str(uuid4())).status_code==404
    path=f"/api/inspections/{uuid4()}"
    assert client.get(path).status_code==404
    assert client.get(path+"/reviews").status_code==404
    assert client.post(path+"/reviews",json={"human_decision":"accept","expected_revision":0}).status_code==404
    assert client.get("/api/quality",params={"batch_id":str(uuid4())}).status_code==404


@pytest.mark.parametrize("payload", [{"human_decision":"scrap","expected_revision":0},
    {"human_decision":"accept","expected_revision":False},
    {"human_decision":"accept","expected_revision":0,"review_comment":"x"*1001},
    {"human_decision":"accept","expected_revision":0,"defect_score":0},
    {"human_decision":"reject","expected_revision":0,"severity":"invented"}])
def test_review_contract(client,payload):
    inspection=upload(client).json()
    assert client.post(f"/api/inspections/{inspection['inspection_id']}/reviews",json=payload).status_code==422


def test_request_limits_and_private_logs(client,caplog):
    assert client.post("/api/inspect",content=b"x"*(5*1024*1024+65537)).status_code==413
    assert client.post(f"/api/inspections/{uuid4()}/reviews",content=b"x"*16385).status_code==413
    with caplog.at_level("INFO",logger="uvicorn.error"):
        result=upload(client).json()
        client.post(f"/api/inspections/{result['inspection_id']}/reviews",json={"human_decision":"accept","review_comment":"PRIVATE_COMMENT","expected_revision":0})
    assert "private-name" not in caplog.text and "PRIVATE_COMMENT" not in caplog.text


def test_storage_errors_are_explicit(client,monkeypatch):
    def fail(*args,**kwargs):
        raise sqlite3.OperationalError("unavailable")
    monkeypatch.setattr(main.store,"save",fail)
    assert upload(client).status_code==503
    monkeypatch.setattr(main.store,"list",fail)
    assert client.get("/api/inspections").status_code==503
    monkeypatch.setattr(main.store,"get",fail)
    assert client.get(f"/api/inspections/{uuid4()}").status_code==503
    monkeypatch.setattr(main.store,"review",fail)
    assert client.post(f"/api/inspections/{uuid4()}/reviews",json={"human_decision":"accept","expected_revision":0}).status_code==503
    monkeypatch.setattr(main.store,"reviews",fail)
    assert client.get(f"/api/inspections/{uuid4()}/reviews").status_code==503


def test_batch_contract_and_statistics(client):
    batch=client.post("/api/batches",json={"name":"A"}).json()
    assert client.post("/api/batches",json={"name":"A"}).status_code==409
    assert client.post("/api/batches",json={"name":"  "}).status_code==422
    assert client.get("/api/batches").json()["items"][0]["batch_id"]==batch["batch_id"]
    assert client.get("/api/quality?minimum=1").status_code==422
    assert client.get("/api/health").json()["storage_status"]=="ready"
    assert client.get("/").status_code==200
    assert client.get("/static/app.js").status_code==200


def test_damage_assessment_is_advisory(client, tmp_path, monkeypatch):
    import hashlib
    import json
    from types import SimpleNamespace

    import numpy as np

    from app.damage import SIZE, VERSION, DamageModel

    # A single split on the normalized RGB score exercises both outcomes.
    path = tmp_path / "forest.npz"
    np.savez(path, templates=np.zeros((4, 2, SIZE, SIZE, 3), dtype=np.uint8),
             nodes=np.array([[0, 1, 1, 2], [0, 0, 1, 1], [0, 0, 2, 2]]),
             votes=np.array([[0, 0], [.1, .8], [.9, .8]]), roots=np.array([0]), labels=["bent"])
    meta = {"version": VERSION, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    (tmp_path / "model.json").write_text(json.dumps(meta))
    classifier = DamageModel(tmp_path)
    monkeypatch.setattr(main.app.state, "damage", classifier)
    prediction = {"model_version": "exp01-rgb32-v1", "anomaly_score": .15, "threshold": .1,
                  "anomaly_detected": True}
    monkeypatch.setitem(main.models, "pcb1", SimpleNamespace(predict=lambda image: prediction))
    record = upload(client).json()
    assessment = record["assessment"]
    assert assessment["damage_detected"] and assessment["suggested_type"] == "bent"
    assert record["human_decision"] is None and record["defect_type"] == "unspecified"
    assert client.get("/api/quality").json()["summary"]["final_decisions"] == 0
    url = f"/api/inspections/{record['inspection_id']}"
    reviewed = client.post(url + "/reviews", json={"human_decision": "accept", "expected_revision": 0}).json()
    assert reviewed["human_decision"] == "accept" and reviewed["assessment"] == assessment
    assert client.get(url).json()["assessment"] == assessment
    assert client.get("/api/inspections").json()["items"][0]["assessment"] == assessment
    classifier.votes[2, 1] = .2
    assert upload(client).json()["assessment"]["suggested_type"] is None
    prediction.update(anomaly_score=.04, anomaly_detected=False)
    clear = upload(client).json()["assessment"]
    assert not clear["damage_detected"] and clear["suggested_type"] is None
    path.write_bytes(b"broken")
    with pytest.raises(ValueError, match="checksum"):
        DamageModel(tmp_path)
