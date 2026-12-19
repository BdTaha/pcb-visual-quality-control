"""Contracts for our from-scratch networks: board family, component type and damage."""
import io
import json

import numpy as np
import pytest
import torch
from fastapi.testclient import TestClient
from PIL import Image

from app import main
from app.baseline import CATEGORIES
from app.damage import NET_VERSION, SIZE, DamageNet
from app.ournet import ImageClassifier, SmallCNN, TabularNet, build, load, save
from app.storage import InspectionStore


def tiny_classifier(directory, labels, version, bias_to=0):
    torch.manual_seed(0)
    network = SmallCNN(len(labels), (4, 8))
    with torch.no_grad():
        network.head[-1].weight.zero_()
        network.head[-1].bias.zero_()
        network.head[-1].bias[bias_to] = 5.0  # deterministic winner
    save(network.eval(), directory, {"version": version, "architecture": "SmallCNN", "widths": [4, 8],
                                     "labels": labels, "resize": 20, "image_size": 16,
                                     "mean": [.5, .5, .5], "std": [.25, .25, .25]})


def png(size=(40, 30), color="green"):
    output = io.BytesIO()
    Image.new("RGB", size, color).save(output, format="PNG")
    return output.getvalue()


def test_weights_round_trip_and_checksum(tmp_path):
    tiny_classifier(tmp_path, ["a", "b", "c"], "test-v1", bias_to=2)
    metadata = json.loads((tmp_path / "model.json").read_text())
    assert metadata["pretrained_weights"] is None and metadata["parameters"] > 0
    model = ImageClassifier(tmp_path, "test-v1")
    result = model.predict(Image.new("RGB", (50, 50), "blue"))
    assert result["label"] == "c" and sum(result["probabilities"].values()) == pytest.approx(1)
    with pytest.raises(ValueError, match="version"):
        load(tmp_path, "other-version")
    (tmp_path / "weights.npz").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="checksum"):
        ImageClassifier(tmp_path, "test-v1")
    with pytest.raises(ValueError, match="architecture"):
        build({"architecture": "Unknown"})


def test_tabular_network_and_damage_net(tmp_path):
    network = TabularNet(4, 3, (8,))
    assert network(torch.zeros(2, 4)).shape == (2, 3)
    from app import damage
    width = len(damage.features(Image.new("RGB", (40, 40)), "pcb1", 1.0,
                                np.zeros((2, SIZE, SIZE, 3), np.uint8)))
    torch.manual_seed(0)
    net = TabularNet(width, 3, (8,)).eval()
    with torch.no_grad():
        net.layers[-1].weight.zero_()
        net.layers[-1].bias.copy_(torch.tensor([4.0, 4.0, -4.0]))
    np.savez(tmp_path / "templates.npz", templates=np.zeros((4, 2, SIZE, SIZE, 3), np.uint8))
    import hashlib
    save(net, tmp_path, {"version": NET_VERSION, "architecture": "TabularNet", "inputs": width, "outputs": 3,
                         "hidden": [8], "labels": ["bent", "melt"],
                         "templates_sha256": hashlib.sha256((tmp_path / "templates.npz").read_bytes()).hexdigest()})
    model = DamageNet(tmp_path)
    result = model.predict(Image.new("RGB", (60, 60), "green"), "pcb2", 1.3)
    assert result == {"version": NET_VERSION, "damage_detected": True, "damage_score": pytest.approx(.982, abs=1e-3),
                      "suggested_type": "bent"}
    (tmp_path / "templates.npz").write_bytes(b"x")
    with pytest.raises(ValueError, match="templates"):
        DamageNet(tmp_path)


@pytest.fixture
def client(tmp_path, monkeypatch):
    models = tmp_path / "models"
    tiny_classifier(models / "board_cnn", list(CATEGORIES), main.BOARD_VERSION, bias_to=2)
    tiny_classifier(models / "part_cnn", ["background", "capacitor", "resistor"], main.PART_VERSION, bias_to=2)
    monkeypatch.setattr(main, "store", InspectionStore(tmp_path / "history.sqlite3"))
    monkeypatch.setattr(main, "MODEL_DIRECTORY", models / "exp01")
    monkeypatch.setattr(main, "PART_LABEL_DIRECTORY", tmp_path / "labels")
    monkeypatch.setenv("PCB_PATCH_MODEL_DIR", str(tmp_path / "missing-patch"))
    with TestClient(main.app) as client:
        yield client


def test_board_cnn_selects_category_and_is_persisted(client):
    health = client.get("/api/health").json()
    assert health["board_classifier"] == main.BOARD_VERSION and health["part_classifier"] == main.PART_VERSION
    record = client.post("/api/inspect", data={"category": "auto"},
                         files={"file": ("board.png", png(), "image/png")}).json()
    assert record["category"] == "pcb3" and record["category_source"] == "automatic"
    assert record["category_classification"]["label"] == "pcb3"
    saved = client.get(f"/api/inspections/{record['inspection_id']}").json()
    assert saved["category_classification"] == record["category_classification"]
    manual = client.post("/api/inspect", data={"category": "pcb1"},
                         files={"file": ("board.png", png(), "image/png")}).json()
    assert manual["category"] == "pcb1" and manual["category_classification"] is None


def test_part_classification_and_labelling(client, tmp_path):
    result = client.post("/api/parts/classify", files={"file": ("part.png", png((64, 64)), "image/png")})
    assert result.status_code == 200 and result.json()["label"] == "resistor"
    assert client.post("/api/parts/classify", files={"file": ("x.png", b"", "image/png")}).status_code == 400
    assert client.post("/api/parts/classify", files={"file": ("x.png", b"not an image", "image/png")}).status_code == 415
    saved = client.post("/api/parts/labels", data={"label": "capacitor"},
                        files={"file": ("part.png", png((300, 300)), "image/png")})
    assert saved.status_code == 201 and saved.json()["examples_for_label"] == 1
    stored = next((tmp_path / "labels" / "capacitor").glob("*.png"))
    assert max(Image.open(stored).size) == 256
    assert client.post("/api/parts/labels", data={"label": "unknown_part"},
                       files={"file": ("part.png", png(), "image/png")}).status_code == 422
    assert client.post("/api/parts/labels", data={"label": "../x"},
                       files={"file": ("part.png", png(), "image/png")}).status_code == 422


def test_part_endpoint_without_model(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", InspectionStore(tmp_path / "history.sqlite3"))
    monkeypatch.setattr(main, "MODEL_DIRECTORY", tmp_path / "missing" / "exp01")
    monkeypatch.setenv("PCB_PATCH_MODEL_DIR", str(tmp_path / "missing-patch"))
    with TestClient(main.app) as client:
        assert client.get("/api/health").json()["part_classifier"] == "none"
        response = client.post("/api/parts/classify", files={"file": ("p.png", png(), "image/png")})
        assert response.status_code == 503


def test_large_flagged_area_is_split_into_classified_zones():
    from app.localization import MAX_ZONES, ZONE, classify_regions, localization_payload

    grid = np.zeros((56, 56), dtype=np.float32)
    grid[5:50, 5:50] = 1.2        # one large flagged area
    grid[10, 10] = grid[40, 40] = 3.0  # two separate peaks
    grid[52:55, 52:55] = 2.0      # one small area, kept as is
    payload = localization_payload({"map": grid, "pixel_threshold": 1.0, "model_version": "test"})
    zones = payload["regions"]
    assert 3 <= len(zones) <= MAX_ZONES
    assert [z["score"] for z in zones] == sorted((z["score"] for z in zones), reverse=True)
    assert all(z["width"] <= ZONE / 224 + 1e-9 for z in zones)

    class Fixed:
        labels = ("background", "resistor")

        def probabilities(self, crops):
            assert all(crop.size[0] > 0 for crop in crops)
            return np.tile([.2, .8], (len(crops), 1))

    named = classify_regions(Image.new("RGB", (300, 200)), zones, Fixed())
    assert all(z["component"] == "resistor" and z["component_confidence"] == pytest.approx(.8) for z in named)
    assert classify_regions(Image.new("RGB", (10, 10)), [], Fixed()) == []
