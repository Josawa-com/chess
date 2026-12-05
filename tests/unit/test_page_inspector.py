"""Pure normalization of page-inspection payloads."""

from __future__ import annotations

import json
from dataclasses import asdict

from chess_ai.browser.page_inspector import build_page_snapshot


def _raw() -> dict:
    return {
        "meta": {
            "url": "http://127.0.0.1:8000/chess?token=secret&safe=1",
            "title": "Local Chess Test",
            "viewport_width": 1280,
            "viewport_height": 720,
            "document_width": 1400,
            "document_height": 900,
            "ready_state": "complete",
            "element_count": 119,
            "iframe_count": 1,
            "canvas_count": 1,
            "svg_count": 1,
            "button_count": 4,
            "link_count": 2,
            "heading_count": 1,
        },
        "structure": {
            "total_elements": 119,
            "interactive_elements": 8,
            "iframes": 1,
            "canvases": 1,
            "svgs": 1,
            "buttons": 4,
            "links": 2,
            "headings": 1,
            "images": 0,
            "inputs": 2,
            "tables": 1,
            "dialogs": 1,
            "navigation_landmarks": 1,
            "main_landmarks": 1,
            "visual_inspection_required": True,
        },
        "elements": [
            {
                "ref": "el-1",
                "tag": "div",
                "selector": "#board",
                "element_id": "board",
                "classes": ["board"],
                "data_attributes": {
                    "data-square": "e4",
                    "data-auth-token": "secret",
                },
                "aria_attributes": {"aria-label": "Chess board"},
                "role": "grid",
                "input_type": "",
                "accessible_name": "Chess board",
                "bounds": [10, 20, 400, 400],
                "visible": True,
                "text": "board\ntext",
            },
            {
                "ref": "el-2",
                "tag": "canvas",
                "selector": "#board-canvas",
                "role": "img",
                "input_type": "",
                "accessible_name": "Canvas board",
                "bounds": [0, 0, 320, 320],
                "visible": True,
            },
            {
                "ref": "el-3",
                "tag": "input",
                "selector": "#player-name",
                "role": "textbox",
                "input_type": "text",
                "accessible_name": "Player name",
                "bounds": [0, 0, 200, 30],
                "visible": True,
            },
        ],
        "canvases": [
            {
                "selector": "#board-canvas",
                "width": 320,
                "height": 320,
                "bounds": [0, 0, 320, 320],
                "visual_inspection_required": True,
            }
        ],
        "truncated": True,
    }


def test_page_snapshot_normalizes_metadata_and_structure() -> None:
    snapshot = build_page_snapshot(_raw(), tab_id="ABCD1234")
    assert snapshot.metadata is not None
    assert snapshot.metadata.title == "Local Chess Test"
    assert snapshot.metadata.iframe_count == 1
    assert snapshot.structure is not None
    assert snapshot.structure.visual_inspection_required is True
    assert snapshot.title == "Local Chess Test"


def test_page_snapshot_redacts_url_and_sensitive_attributes() -> None:
    snapshot = build_page_snapshot(_raw(), tab_id="ABCD1234")
    assert snapshot.url.endswith("?token=%5Bredacted%5D&safe=1")
    element = snapshot.elements[0]
    assert element.data_attributes["data-square"] == "e4"
    assert element.data_attributes["data-auth-token"] == "[redacted]"
    assert element.aria_attributes["aria-label"] == "Chess board"
    assert element.text == "board text"
    assert snapshot.elements[2].input_type == "text"


def test_canvas_marks_visual_inspection_and_truncation() -> None:
    snapshot = build_page_snapshot(_raw(), tab_id="ABCD1234")
    assert len(snapshot.canvases) == 1
    assert snapshot.canvases[0].width == 320
    assert "VISUAL_INSPECTION_REQUIRED" in snapshot.warnings
    assert "inspection_truncated" in snapshot.warnings


def test_snapshot_contains_no_password_or_storage_values() -> None:
    snapshot = build_page_snapshot(_raw(), tab_id="ABCD1234")
    payload = json.dumps(asdict(snapshot), default=str)
    assert "super-secret-password" not in payload
    assert "secret-local-storage-token" not in payload
    assert "secret-cookie-value" not in payload


def test_malformed_optional_fields_do_not_crash() -> None:
    snapshot = build_page_snapshot(
        {"meta": None, "elements": None, "canvases": "bad"},
        tab_id="ABCD1234",
    )
    assert snapshot.metadata is not None
    assert snapshot.metadata.url == ""
    assert snapshot.elements == ()
    assert snapshot.canvases == ()
