"""EDIFACT syntax layer (ISO 9735): service characters, segments and the tokenizer.

This module knows nothing about MSCONS. It only turns raw text into segments.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

UNA_TAG = "UNA"
UNA_SERVICE_STRING_LENGTH = 6
_SEGMENT_TAG = re.compile(r"^[A-Z]{3}$")
_SKIPPED_BETWEEN_SEGMENTS = "\r\n\t "


class EdifactSyntaxError(ValueError):
    """The text cannot be split into EDIFACT segments."""

    def __init__(self, message: str, position: int | None = None) -> None:
        super().__init__(message)
        self.position = position


@dataclass(frozen=True)
class Delimiters:
    """Service characters, either the UNOC defaults or the ones declared in UNA."""

    component: str = ":"
    element: str = "+"
    decimal: str = "."
    release: str = "?"
    reserved: str = " "
    segment: str = "'"

    @classmethod
    def from_una(cls, service_string: str) -> Delimiters:
        if len(service_string) != UNA_SERVICE_STRING_LENGTH:
            raise EdifactSyntaxError("UNA must declare exactly 6 service characters", 0)
        component, element, decimal, release, reserved, segment = tuple(service_string)
        if len({component, element, release, segment}) != 4:
            raise EdifactSyntaxError("UNA service characters must be distinct", 0)
        return cls(component, element, decimal, release, reserved, segment)

    def escape(self, value: str) -> str:
        """Put the release character in front of every service character in ``value``."""
        specials = {self.component, self.element, self.release, self.segment}
        return "".join(f"{self.release}{ch}" if ch in specials else ch for ch in value)


@dataclass(frozen=True)
class Segment:
    """One segment. ``elements`` excludes the tag; each element is a tuple of components.

    ``position`` is the 1-based segment number inside the interchange (UNA not counted).
    """

    tag: str
    elements: tuple[tuple[str, ...], ...]
    position: int

    def value(self, element: int, component: int = 0) -> str | None:
        """Return the component value, or ``None`` if it is absent or empty."""
        if element >= len(self.elements):
            return None
        components = self.elements[element]
        if component >= len(components):
            return None
        return components[component] or None

    @property
    def qualifier(self) -> str | None:
        """By EDIFACT convention the first component of the first element qualifies a segment."""
        return self.value(0, 0)

    @property
    def label(self) -> str:
        return f"{self.tag}+{self.qualifier}" if self.qualifier else self.tag

    def render(self, delimiters: Delimiters | None = None) -> str:
        d = delimiters or Delimiters()
        elements = [d.component.join(d.escape(c) for c in element) for element in self.elements]
        return d.element.join([self.tag, *elements]) + d.segment


def tokenize(text: str) -> tuple[Delimiters, list[Segment]]:
    """Split an interchange into segments, honouring UNA and the release character."""
    content = text.lstrip("﻿" + _SKIPPED_BETWEEN_SEGMENTS)
    if not content:
        raise EdifactSyntaxError("Input is empty")

    delimiters = Delimiters()
    if content.startswith(UNA_TAG):
        service_string = content[len(UNA_TAG) : len(UNA_TAG) + UNA_SERVICE_STRING_LENGTH]
        delimiters = Delimiters.from_una(service_string)
        content = content[len(UNA_TAG) + UNA_SERVICE_STRING_LENGTH :]

    return delimiters, list(_Tokenizer(content, delimiters).segments())


class _Tokenizer:
    """Single-pass state machine: characters → components → elements → segments."""

    def __init__(self, content: str, delimiters: Delimiters) -> None:
        self._content = content
        self._d = delimiters

    def segments(self) -> Iterator[Segment]:
        d = self._d
        elements: list[list[str]] = [[]]
        component: list[str] = []
        position = 0
        at_segment_start = True
        index = 0

        while index < len(self._content):
            char = self._content[index]
            if at_segment_start and char in _SKIPPED_BETWEEN_SEGMENTS:
                index += 1
                continue
            at_segment_start = False

            if char == d.release:
                if index + 1 >= len(self._content):
                    raise EdifactSyntaxError("Release character at end of input", position + 1)
                component.append(self._content[index + 1])
                index += 2
                continue

            if char == d.segment:
                elements[-1].append("".join(component))
                position += 1
                yield self._build_segment(elements, position)
                elements, component, at_segment_start = [[]], [], True
            elif char == d.element:
                elements[-1].append("".join(component))
                elements.append([])
                component = []
            elif char == d.component:
                elements[-1].append("".join(component))
                component = []
            else:
                component.append(char)
            index += 1

        if not at_segment_start:
            raise EdifactSyntaxError("Last segment has no segment terminator", position + 1)
        if position == 0:
            raise EdifactSyntaxError("Input contains no segments")

    @staticmethod
    def _build_segment(elements: list[list[str]], position: int) -> Segment:
        tag_element = elements[0]
        tag = tag_element[0] if tag_element else ""
        if not _SEGMENT_TAG.match(tag) or len(tag_element) > 1:
            raise EdifactSyntaxError(f"Invalid segment tag '{tag}'", position)
        return Segment(tag, tuple(tuple(e) for e in elements[1:]), position)
