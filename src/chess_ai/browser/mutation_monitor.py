"""MutationObserver injection and frame attachment."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Mapping
from typing import Any

from chess_ai.browser.observer_models import MutationEvent, MutationEventType
from chess_ai.browser.privacy import (
    redact_url,
    safe_attribute_value,
    sanitize_identifier,
    sanitize_text,
)
from chess_ai.core.config import ObserverSettings
from chess_ai.core.logging import get_logger
from chess_ai.errors import ObserverError

log = get_logger("browser.mutation")

_INSTALL_SCRIPT = r"""
(config) => {
  if (window.__nexusMutationObserver) {
    return {installed: true, frames: 1, reused: true};
  }
  const IGNORE_TAGS = new Set(['script', 'style', 'link', 'meta', 'noscript', 'template', 'head']);
  const pending = [];
  const observers = [];
  const observedRoots = new WeakSet();
  let timer = null;
  let disposed = false;
  let dropped = 0;

  const textOf = (node) => {
    if (!node) return '';
    const value = node.nodeType === 3 ? node.nodeValue : (node.innerText || node.textContent || '');
    return String(value || '').replace(/\s+/g, ' ').trim().slice(0, config.maxText);
  };
  const cssEscape = (value) => {
    if (window.CSS && CSS.escape) return CSS.escape(value);
    return String(value).replace(/[^a-zA-Z0-9_-]/g, '\\$&');
  };
  const selectorFor = (el) => {
    if (!el || el.nodeType !== 1) return '';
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
  const ignored = (el) => {
    if (!el || el.nodeType !== 1) return false;
    if (IGNORE_TAGS.has(el.tagName.toLowerCase())) return true;
    return Boolean(el.closest('script,style,noscript,template'));
  };
  const base = (el, textNode) => {
    const text = textNode ? String(textNode.nodeValue || '') : textOf(el);
    const classes = el && el.classList ? Array.from(el.classList).slice(0, 3).join(' ') : '';
    return {
      element_tag: el ? el.tagName.toLowerCase() : '',
      element_id: el ? String(el.id || '').slice(0, 120) : '',
      element_class: classes.slice(0, 160),
      selector: selectorFor(el),
      short_text_summary: text,
    };
  };
  const summarize = (record) => {
    const target = record.target && record.target.nodeType === 1
      ? record.target
      : (record.target ? record.target.parentElement : null);
    if (ignored(target)) return [];
    const events = [];
    if (record.type === 'attributes') {
      const name = String(record.attributeName || '');
      const value = target ? target.getAttribute(name) : null;
      events.push({
        ...base(target, null),
        event_type: 'ATTRIBUTE_CHANGED',
        changed_attribute: name,
        old_value: String(record.oldValue || '').slice(0, 160),
        new_value: String(value || '').slice(0, 160),
      });
    } else if (record.type === 'characterData') {
      events.push({
        ...base(target, record.target),
        event_type: 'TEXT_CHANGED',
        old_value: String(record.oldValue || '').slice(0, 160),
        new_value: String(record.target.nodeValue || '').slice(0, 160),
      });
    } else if (record.type === 'childList') {
      for (const node of Array.from(record.addedNodes || [])) {
        if (node.nodeType === 1) {
          events.push({
            ...base(node, null),
            event_type: 'ELEMENT_ADDED',
            new_value: String(node.tagName || '').toLowerCase(),
          });
          attachNodeShadows(node);
        } else if (node.nodeType === 3) {
          events.push({
            ...base(target, node),
            event_type: 'TEXT_CHANGED',
            new_value: String(node.nodeValue || '').slice(0, 160),
          });
        }
      }
      for (const node of Array.from(record.removedNodes || [])) {
        if (node.nodeType === 1) {
          events.push({
            ...base(node, null),
            event_type: 'ELEMENT_REMOVED',
            old_value: String(node.tagName || '').toLowerCase(),
          });
        }
      }
      if (!record.addedNodes.length && !record.removedNodes.length) {
        events.push({...base(target, null), event_type: 'DOM_CHANGE'});
      }
    }
    return events;
  };
  const emit = () => {
    timer = null;
    if (disposed || pending.length === 0) return;
    const batch = pending.splice(0, config.maxEventsPerBatch);
    if (pending.length > config.maxPending) {
      dropped += pending.length - config.maxPending;
      pending.splice(0, pending.length - config.maxPending);
    }
    if (typeof window.__nexusMutationSink === 'function') {
      try {
        window.__nexusMutationSink(batch);
      } catch (_) {
        // Binding teardown is best effort. Never break the observed page.
      }
    }
  };
  const schedule = () => {
    if (timer === null) timer = setTimeout(emit, config.batchIntervalMs);
  };
  const onMutations = (records) => {
    if (disposed) return;
    for (const record of records) {
      for (const event of summarize(record)) {
        if (pending.length >= config.maxPending) {
          dropped += 1;
          continue;
        }
        pending.push(event);
      }
    }
    schedule();
  };
  const attach = (root) => {
    if (disposed || !root || observedRoots.has(root)) return;
    observedRoots.add(root);
    try {
      const observer = new MutationObserver(onMutations);
      observer.observe(root, {
        subtree: true,
        childList: true,
        attributes: true,
        attributeOldValue: true,
        characterData: true,
        characterDataOldValue: true,
      });
      observers.push(observer);
    } catch (_) {
      // Closed shadow roots and unsupported roots are intentionally ignored.
    }
  };
  const attachNodeShadows = (node) => {
    if (!config.includeShadowDom || !node || node.nodeType !== 1) return;
    if (node.shadowRoot) attach(node.shadowRoot);
    for (const child of Array.from(node.querySelectorAll('*'))) {
      if (child.shadowRoot) attach(child.shadowRoot);
    }
  };
  attach(document.documentElement);
  if (config.includeShadowDom) {
    for (const el of Array.from(document.querySelectorAll('*'))) {
      if (el.shadowRoot) attach(el.shadowRoot);
    }
  }
  window.__nexusMutationObserver = {
    dispose: () => {
      disposed = true;
      if (timer !== null) clearTimeout(timer);
      timer = null;
      for (const observer of observers) {
        try { observer.disconnect(); } catch (_) {}
      }
      observers.length = 0;
      pending.length = 0;
      delete window.__nexusMutationObserver;
    },
    stats: () => ({
      pending: pending.length,
      observed_roots: observers.length,
      dropped,
      disposed,
    }),
  };
  return {
    installed: true,
    frames: 1,
    reused: false,
    shadow_dom: config.includeShadowDom,
    dropped,
  };
}
"""


class MutationMonitor:
    """Install the JavaScript observer in every accessible frame."""

    def __init__(
        self,
        page: Any,
        *,
        tab_id: str,
        settings: ObserverSettings,
        on_batch: Callable[[list[dict[str, Any]]], None],
    ) -> None:
        self._page = page
        self._tab_id = tab_id
        self._settings = settings
        self._on_batch = on_batch
        self._running = False
        self._tasks: set[asyncio.Task[None]] = set()
        self._bound = False

    @property
    def running(self) -> bool:
        return self._running

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        try:
            await self._page.expose_function("__nexusMutationSink", self._handle_binding)
            self._bound = True
        except Exception:
            # Re-exposing an existing binding is harmless; verify it below.
            self._bound = False
        binding_type = await self._page.evaluate(
            "() => typeof window.__nexusMutationSink"
        )
        if binding_type != "function":
            raise ObserverError("MutationObserver binding could not be installed")
        self._page.on("frameattached", self._on_frame_attached)
        self._page.on("framenavigated", self._on_frame_navigated)
        installed = await self._install_all()
        if installed == 0:
            raise ObserverError("MutationObserver could not be installed in any frame")

    async def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._page.remove_listener("frameattached", self._on_frame_attached)
        self._page.remove_listener("framenavigated", self._on_frame_navigated)
        for task in list(self._tasks):
            task.cancel()
        self._tasks.clear()
        for frame in self._page.frames:
            try:
                await asyncio.wait_for(
                    frame.evaluate("() => window.__nexusMutationObserver && window.__nexusMutationObserver.dispose()"),
                    timeout=2.0,
                )
            except Exception:
                continue

    def _handle_binding(self, payload: object) -> None:
        if not self._running or not isinstance(payload, list):
            return
        batch = [item for item in payload if isinstance(item, dict)]
        if batch:
            self._on_batch(batch)

    async def _install_all(self) -> int:
        frames = self._page.frames if self._settings.include_iframes else [self._page.main_frame]
        installed = 0
        for frame in frames:
            if await self._install_frame(frame):
                installed += 1
        return installed

    async def _install_frame(self, frame: Any) -> bool:
        if not self._running:
            return False
        config = {
            "batchIntervalMs": self._settings.batch_interval_ms,
            "maxEventsPerBatch": self._settings.max_events_per_batch,
            "maxPending": max(10, self._settings.max_events_per_batch * 4),
            "maxText": self._settings.max_text_length,
            "includeShadowDom": self._settings.include_shadow_dom,
        }
        try:
            await asyncio.wait_for(frame.evaluate(_INSTALL_SCRIPT, config), timeout=5.0)
            return True
        except Exception as exc:
            log.debug(
                "MutationObserver install failed for a frame",
                extra={
                    "event": "browser.observer_frame_failed",
                    "data": {"url": redact_url(frame.url), "error": str(exc)[:200]},
                },
            )
            return False

    def _on_frame_attached(self, frame: Any) -> None:
        if not self._settings.include_iframes:
            return
        task = asyncio.create_task(self._install_later(frame))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _on_frame_navigated(self, frame: Any) -> None:
        if not self._settings.include_iframes and frame != self._page.main_frame:
            return
        task = asyncio.create_task(self._install_later(frame))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _install_later(self, frame: Any) -> None:
        await asyncio.sleep(0.05)
        await self._install_frame(frame)


def build_mutation_event(
    raw: Mapping[str, Any],
    *,
    tab_id: str,
    max_text: int = 160,
) -> MutationEvent | None:
    """Normalize one JavaScript mutation summary into a bounded event."""
    type_value = str(raw.get("event_type") or "").upper()
    try:
        event_type = MutationEventType(type_value)
    except ValueError:
        event_type = MutationEventType.DOM_CHANGE

    attribute = sanitize_identifier(str(raw.get("changed_attribute") or ""), max_length=80)
    if event_type is MutationEventType.TEXT_CHANGED:
        old_value = sanitize_text(str(raw.get("old_value") or ""), max_length=max_text)
        new_value = sanitize_text(str(raw.get("new_value") or ""), max_length=max_text)
    else:
        old_value = safe_attribute_value(
            attribute, str(raw.get("old_value") or ""), max_length=max_text
        )
        new_value = safe_attribute_value(
            attribute, str(raw.get("new_value") or ""), max_length=max_text
        )

    return MutationEvent.create(
        tab_id=tab_id,
        event_type=event_type,
        element_tag=sanitize_identifier(str(raw.get("element_tag") or ""), max_length=32),
        element_id=sanitize_identifier(str(raw.get("element_id") or ""), max_length=120),
        element_class=sanitize_text(str(raw.get("element_class") or ""), max_length=160),
        selector=sanitize_identifier(str(raw.get("selector") or ""), max_length=240),
        changed_attribute=attribute,
        old_value=old_value,
        new_value=new_value,
        short_text_summary=sanitize_text(
            str(raw.get("short_text_summary") or ""), max_length=max_text
        ),
        event_source="mutation_observer",
    )
