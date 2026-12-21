from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime

import pytest

from accounts.domain.shared.ddd import AggregateRoot, DomainEvent, Entity, ValueObject

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class _Thing(Entity[str]):
    pass


class _OtherThing(Entity[str]):
    pass


class _Root(AggregateRoot[str]):
    def do(self) -> None:
        self._record(DomainEvent(event_id="e1", occurred_at=NOW, aggregate_id=self.id, type="T"))


def test_entity_igualdad_por_identidad() -> None:
    assert _Thing("a") == _Thing("a")
    assert _Thing("a") != _Thing("b")
    assert _Thing("a") != _OtherThing("a")  # tipo distinto
    assert _Thing("a") != "a"
    assert hash(_Thing("a")) == hash(_Thing("a"))
    thing = _Thing("a")
    assert thing == thing  # noqa: PLR0124 - mismo objeto


def test_entity_expone_id() -> None:
    assert _Thing("x").id == "x"


def test_aggregate_root_entrega_eventos_una_sola_vez() -> None:
    root = _Root("r1")
    assert root.pull_events() == ()
    root.do()
    root.do()
    events = root.pull_events()
    assert isinstance(events, tuple)
    assert [e.event_id for e in events] == ["e1", "e1"]
    assert root.pull_events() == ()  # limpia


def test_domain_event_es_inmutable_y_con_schema_version() -> None:
    event = DomainEvent(event_id="e", occurred_at=NOW, aggregate_id="a", type="T")
    assert event.schema_version == "1"
    with pytest.raises(FrozenInstanceError):
        event.type = "OTHER"  # type: ignore[misc]


def test_value_object_es_marcador_sin_estado() -> None:
    assert ValueObject.__slots__ == ()
