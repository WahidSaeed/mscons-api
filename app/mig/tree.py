"""The parsed message as a tree of segment groups."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

from app.edifact.syntax import Segment


@dataclass
class GroupNode:
    """One group instance in a parsed message, e.g. one SG6 (one location).

    Children are segments and nested groups in message order. The root node is ``MESSAGE``.
    """

    name: str
    """Group name such as ``SG6``; the root is ``MESSAGE``."""
    children: list[Segment | GroupNode] = field(default_factory=list)
    """Segments and nested ``GroupNode``s, in message order."""

    def segments(self, tag: str | None = None, qualifier: str | None = None) -> list[Segment]:
        """Direct child segments, optionally filtered by tag and qualifier."""
        return [
            child
            for child in self.children
            if isinstance(child, Segment)
            and (tag is None or child.tag == tag)
            and (qualifier is None or child.qualifier == qualifier)
        ]

    def first(self, tag: str, qualifier: str | None = None) -> Segment | None:
        """The first direct child segment with this tag (and qualifier), or ``None``."""
        matches = self.segments(tag, qualifier)
        return matches[0] if matches else None

    def groups(self, name: str) -> list[GroupNode]:
        """Direct child groups with this name, e.g. ``node.groups("SG9")``."""
        return [c for c in self.children if isinstance(c, GroupNode) and c.name == name]

    def find(self, path: str, qualifier: str | None = None) -> list[Segment]:
        """Resolve a relative path such as ``SG7/RFF`` (groups, then a segment tag)."""
        *group_names, tag = path.split("/")
        nodes: list[GroupNode] = [self]
        for name in group_names:
            nodes = [group for node in nodes for group in node.groups(name)]
        return [segment for node in nodes for segment in node.segments(tag, qualifier)]

    def find_first(self, path: str, qualifier: str | None = None) -> Segment | None:
        """First result of ``find``, or ``None``."""
        matches = self.find(path, qualifier)
        return matches[0] if matches else None

    def walk(self, path: str = "") -> Iterator[tuple[str, Segment]]:
        """All segments depth-first, with their group path (e.g. ``SG5/SG6/SG9``)."""
        for child in self.children:
            if isinstance(child, Segment):
                yield path, child
            else:
                yield from child.walk(f"{path}/{child.name}" if path else child.name)

    def all_segments(self) -> Iterator[Segment]:
        """Every segment in this subtree, depth-first in message order."""
        return (segment for _, segment in self.walk())
