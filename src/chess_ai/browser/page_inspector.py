"""Bounded, read-only page and DOM inspection."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from chess_ai.browser.privacy import (
    redact_url,
    safe_attribute_value,
    sanitize_identifier,
    sanitize_text,
)
from chess_ai.browser.tab_manager import TabManager
from chess_ai.contracts import (
    CanvasSummary,
    DOMElementSummary,
    PageMetadata,
    PageSnapshot,
    PageStructureSummary,
)
from chess_ai.core.config import BrowserSettings
from chess_ai.errors import BrowserNotRunningError

_INSPECT_SCRIPT = r"""
(config) => {
  const MAX_TEXT = config.maxText;
  const MAX_ELEMENTS = config.maxElements;
  const MAX_ATTRS = config.maxAttributes;

  const txt = (value, limit) => {
    const text = String(value || '').replace(/\s+/g, ' ').trim();
    return text.length > limit ? text.slice(0, Math.max(0, limit - 1)) + '…' : text;
  };
  const cssEscape = (value) => {
    if (window.CSS && CSS.escape) return CSS.escape(value);
    return String(value).replace(/[^a-zA-Z0-9_-]/g, '\\$&');
  };
  const selectorFor = (el) => {
    if (el.id) return '#' + cssEscape(el.id);
    const parts = [];
    let node = el;
    while (node && node.nodeType === 1 && parts.length < 4) {
      let part = node.tagName.toLowerCase();
      if (node.classList && node.classList.length) {
        part += '.' + Array.from(node.classList).slice(0, 2).map(cssEscape).join('.');
      }
      const parent = node.parentElement;
      if (parent) {
        const sameTag = Array.from(parent.children).filter((child) => child.tagName === node.tagName);
        if (sameTag.length > 1) part += ':nth-of-type(' + (sameTag.indexOf(node) + 1) + ')';
      }
      parts.unshift(part);
      node = parent;
    }
    return parts.join(' > ').slice(0, 240);
  };
  const visible = (el, rect) => {
    const style = getComputedStyle(el);
    return rect.width > 0 && rect.height > 0 && style.display !== 'none' &&
      style.visibility !== 'hidden' && Number(style.opacity || '1') > 0;
  };
  const safeAttrs = (el, prefix, max) => {
    const out = {};
    const entries = Array.from(el.attributes || []).filter((a) => a.name.startsWith(prefix));
    const chessKeys = /^data-(chess-fixture|current-fen|initial-fen|move-history|moves|side-to-move|orientation|square|piece|game-status)$/;
    for (const attr of entries.slice(0, max)) {
      const limit = chessKeys.test(attr.name) ? config.maxChessData : 160;
      out[attr.name] = attr.value.slice(0, limit);
    }
    return out;
  };
  const accessibleName = (el) => {
    const direct = el.getAttribute('aria-label') || el.getAttribute('alt') ||
      el.getAttribute('title') || el.getAttribute('placeholder') || '';
    if (direct) return txt(direct, MAX_TEXT);
    const labelledBy = el.getAttribute('aria-labelledby');
    if (labelledBy) {
      const label = labelledBy.split(/\s+/).map((id) => document.getElementById(id))
        .filter(Boolean).map((node) => node.textContent || '').join(' ');
      if (label.trim()) return txt(label, MAX_TEXT);
    }
    const tag = el.tagName.toLowerCase();
    if (tag === 'input' || tag === 'select' || tag === 'textarea') {
      const labels = el.labels ? Array.from(el.labels).map((label) => label.textContent || '') : [];
      if (labels.join(' ').trim()) return txt(labels.join(' '), MAX_TEXT);
      return txt(el.getAttribute('name') || '', MAX_TEXT);
    }
    return txt(el.innerText || el.textContent || '', MAX_TEXT);
  };
  const summarize = (el, index) => {
    const tag = el.tagName.toLowerCase();
    if (tag === 'input' && String(el.type).toLowerCase() === 'password') return null;
    const rect = el.getBoundingClientRect();
    return {
      ref: 'el-' + (index + 1),
      tag,
      selector: selectorFor(el),
      element_id: String(el.id || '').slice(0, 120),
      classes: Array.from(el.classList || []).slice(0, 5),
      data_attributes: safeAttrs(el, 'data-', MAX_ATTRS),
      aria_attributes: safeAttrs(el, 'aria-', MAX_ATTRS),
      role: String(el.getAttribute('role') || tag).slice(0, 64),
      input_type: tag === 'input' ? String(el.type || 'text').slice(0, 32) : '',
      accessible_name: accessibleName(el),
      bounds: [Math.round(rect.left), Math.round(rect.top), Math.round(rect.width), Math.round(rect.height)],
      visible: visible(el, rect),
      text: txt(el.childElementCount === 0 ? (el.textContent || '') : (el.innerText || ''), MAX_TEXT),
    };
  };
  const query = 'a,button,input,select,textarea,img,canvas,svg,table,dialog,nav,main,h1,h2,h3,' +
    '[role],[contenteditable],[data-chess-fixture],[data-square],[data-piece],' +
    '[data-side-to-move],[data-current-fen],[data-initial-fen],[data-move-history],[data-orientation]';
  const nodes = Array.from(document.querySelectorAll(query)).slice(0, MAX_ELEMENTS);
  const elements = nodes.map(summarize).filter(Boolean);
  const canvasNodes = Array.from(document.querySelectorAll('canvas')).slice(0, 20);
  const canvases = canvasNodes.map((el) => {
    const rect = el.getBoundingClientRect();
    return {
      selector: selectorFor(el),
      width: Number(el.width || Math.round(rect.width)),
      height: Number(el.height || Math.round(rect.height)),
      bounds: [Math.round(rect.left), Math.round(rect.top), Math.round(rect.width), Math.round(rect.height)],
      visual_inspection_required: true,
    };
  });
  const all = Array.from(document.querySelectorAll('*'));
  const meta = {
    url: location.href,
    title: document.title || '',
    viewport_width: window.innerWidth,
    viewport_height: window.innerHeight,
    document_width: Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0),
    document_height: Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0),
    ready_state: document.readyState,
    element_count: all.length,
    iframe_count: document.querySelectorAll('iframe').length,
    canvas_count: canvasNodes.length,
    svg_count: document.querySelectorAll('svg').length,
    button_count: document.querySelectorAll('button').length,
    link_count: document.querySelectorAll('a[href]').length,
    heading_count: document.querySelectorAll('h1,h2,h3,h4,h5,h6').length,
  };
  const structure = {
    total_elements: all.length,
    interactive_elements: document.querySelectorAll('a,button,input,select,textarea,[role],[contenteditable]').length,
    iframes: meta.iframe_count,
    canvases: meta.canvas_count,
    svgs: meta.svg_count,
    buttons: meta.button_count,
    links: meta.link_count,
    headings: meta.heading_count,
    images: document.querySelectorAll('img').length,
    inputs: document.querySelectorAll('input,select,textarea').length,
    tables: document.querySelectorAll('table').length,
    dialogs: document.querySelectorAll('dialog,[role="dialog"]').length,
    navigation_landmarks: document.querySelectorAll('nav,[role="navigation"]').length,
    main_landmarks: document.querySelectorAll('main,[role="main"]').length,
    visual_inspection_required: canvasNodes.length > 0,
  };
  return {meta, structure, elements, canvases, truncated: nodes.length >= MAX_ELEMENTS};
}
"""


class PageInspector:
    """Read page structure without clicking, typing, or reading secrets."""

    def __init__(
        self,
        tab_manager: TabManager,
        settings: BrowserSettings,
        *,
        max_elements: int = 300,
        max_text: int = 160,
        max_attributes: int = 20,
        max_chess_text: int = 5000,
    ) -> None:
        self._tabs = tab_manager
        self._settings = settings
        self._max_elements = max_elements
        self._max_text = max_text
        self._max_attributes = max_attributes
        self._max_chess_text = max_chess_text

    async def inspect(self, tab_id: str | None = None) -> PageSnapshot:
        tab, page = await self._tabs.selected_page(tab_id)
        return await self.inspect_page(tab, page)

    async def inspect_page(self, tab_id: str, page: Any) -> PageSnapshot:
        if page.is_closed():
            raise BrowserNotRunningError("page is closed", details={"tab_id": tab_id})
        raw = await page.evaluate(
            _INSPECT_SCRIPT,
            {
                "maxElements": self._max_elements,
                "maxText": self._max_text,
                "maxAttributes": self._max_attributes,
                "maxChessData": self._max_chess_text,
            },
        )
        if not isinstance(raw, dict):
            raise BrowserNotRunningError("page inspection returned an invalid payload")
        return build_page_snapshot(
            raw,
            tab_id=tab_id,
            max_text=self._max_text,
            max_chess_text=self._max_chess_text,
        )


def build_page_snapshot(
    raw: Mapping[str, Any],
    *,
    tab_id: str,
    max_text: int = 160,
    max_chess_text: int = 5000,
) -> PageSnapshot:
    """Normalize raw JavaScript output. Pure and unit-testable."""
    meta_value = raw.get("meta")
    meta_raw: Mapping[str, Any] = meta_value if isinstance(meta_value, Mapping) else {}
    structure_value = raw.get("structure")
    structure_raw: Mapping[str, Any] = (
        structure_value if isinstance(structure_value, Mapping) else {}
    )
    elements_value = raw.get("elements")
    elements_raw: Sequence[Any] = (
        elements_value if isinstance(elements_value, Sequence) else []
    )
    canvases_value = raw.get("canvases")
    canvases_raw: Sequence[Any] = (
        canvases_value if isinstance(canvases_value, Sequence) else []
    )

    metadata = PageMetadata(
        url=redact_url(str(meta_raw.get("url") or "")),
        title=sanitize_text(str(meta_raw.get("title") or ""), max_length=200),
        viewport_width=_int(meta_raw.get("viewport_width")),
        viewport_height=_int(meta_raw.get("viewport_height")),
        document_width=_int(meta_raw.get("document_width")),
        document_height=_int(meta_raw.get("document_height")),
        ready_state=sanitize_identifier(
            str(meta_raw.get("ready_state") or "unknown"),
            max_length=32,
        ),
        element_count=_int(meta_raw.get("element_count")),
        iframe_count=_int(meta_raw.get("iframe_count")),
        canvas_count=_int(meta_raw.get("canvas_count")),
        svg_count=_int(meta_raw.get("svg_count")),
        button_count=_int(meta_raw.get("button_count")),
        link_count=_int(meta_raw.get("link_count")),
        heading_count=_int(meta_raw.get("heading_count")),
    )
    structure = PageStructureSummary(
        total_elements=_int(structure_raw.get("total_elements")),
        interactive_elements=_int(structure_raw.get("interactive_elements")),
        iframes=_int(structure_raw.get("iframes")),
        canvases=_int(structure_raw.get("canvases")),
        svgs=_int(structure_raw.get("svgs")),
        buttons=_int(structure_raw.get("buttons")),
        links=_int(structure_raw.get("links")),
        headings=_int(structure_raw.get("headings")),
        images=_int(structure_raw.get("images")),
        inputs=_int(structure_raw.get("inputs")),
        tables=_int(structure_raw.get("tables")),
        dialogs=_int(structure_raw.get("dialogs")),
        navigation_landmarks=_int(structure_raw.get("navigation_landmarks")),
        main_landmarks=_int(structure_raw.get("main_landmarks")),
        visual_inspection_required=bool(structure_raw.get("visual_inspection_required")),
    )

    elements_: list[DOMElementSummary] = []
    for item in elements_raw:
        if not isinstance(item, Mapping):
            continue
        data_attributes = _safe_mapping(
            item.get("data_attributes"),
            max_text=160,
            max_chess_text=max_chess_text,
        )
        aria_attributes = _safe_mapping(item.get("aria_attributes"), max_text=160)
        bounds = _bounds(item.get("bounds"))
        classes = tuple(
            sanitize_identifier(str(value), max_length=64)
            for value in _sequence(item.get("classes"))[:5]
        )
        elements_.append(
            DOMElementSummary(
                ref=sanitize_identifier(str(item.get("ref") or ""), max_length=32),
                tag=sanitize_identifier(str(item.get("tag") or ""), max_length=32),
                selector=sanitize_identifier(str(item.get("selector") or ""), max_length=240),
                element_id=sanitize_identifier(str(item.get("element_id") or ""), max_length=120),
                classes=classes,
                data_attributes=data_attributes,
                aria_attributes=aria_attributes,
                role=sanitize_identifier(str(item.get("role") or ""), max_length=64),
                input_type=sanitize_identifier(
                    str(item.get("input_type") or ""),
                    max_length=32,
                ),
                accessible_name=sanitize_text(
                    str(item.get("accessible_name") or ""), max_length=max_text
                ),
                bounds=bounds,
                visible=bool(item.get("visible", True)),
                text=sanitize_text(str(item.get("text") or ""), max_length=max_text),
            )
        )

    canvases: list[CanvasSummary] = []
    for item in canvases_raw:
        if not isinstance(item, Mapping):
            continue
        canvases.append(
            CanvasSummary(
                selector=sanitize_identifier(str(item.get("selector") or ""), max_length=240),
                width=_int(item.get("width")),
                height=_int(item.get("height")),
                bounds=_bounds(item.get("bounds")),
                visual_inspection_required=True,
            )
        )

    warnings = ["untrusted_content"]
    if canvases:
        warnings.append("VISUAL_INSPECTION_REQUIRED")
    if raw.get("truncated"):
        warnings.append("inspection_truncated")

    return PageSnapshot(
        tab_id=tab_id,
        url=metadata.url,
        title=metadata.title,
        metadata=metadata,
        structure=structure,
        elements=tuple(elements_),
        canvases=tuple(canvases),
        warnings=tuple(warnings),
        truncated=bool(raw.get("truncated")),
    )


def _int(value: object) -> int:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return 0


def _sequence(value: object) -> list[Any]:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return list(value)
    return []


def _bounds(value: object) -> tuple[int, int, int, int] | None:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        return None
    if len(value) != 4:
        return None
    try:
        return (int(value[0]), int(value[1]), int(value[2]), int(value[3]))
    except (TypeError, ValueError):
        return None


_CHESS_DATA_KEYS = {
    "data-chess-fixture",
    "data-current-fen",
    "data-initial-fen",
    "data-move-history",
    "data-moves",
    "data-side-to-move",
    "data-orientation",
    "data-square",
    "data-piece",
}


def _safe_mapping(
    value: object,
    *,
    max_text: int,
    max_chess_text: int = 5000,
) -> dict[str, str]:
    if not isinstance(value, Mapping):
        return {}
    result: dict[str, str] = {}
    for key, item in list(value.items())[:20]:
        name = sanitize_identifier(str(key), max_length=80)
        limit = max_chess_text if name in _CHESS_DATA_KEYS else max_text
        result[name] = safe_attribute_value(name, str(item), max_length=limit)
    return result
