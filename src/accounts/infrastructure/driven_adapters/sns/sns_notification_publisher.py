"""Publisher de notificaciones fan-out a SNS.

Adjunta el esquema versionado como message attribute (MSG-O-004) y traduce el fallo
tecnico sin propagarlo crudo.
"""

from __future__ import annotations

import json
from typing import Any

from accounts.domain.accounts.ports.messaging import INotificationPublisher
from accounts.domain.shared.ddd import DomainEvent
from accounts.domain.shared.errors import TechnicalError
from accounts.infrastructure.driven_adapters.event_message import to_message


class SnsNotificationPublisher(INotificationPublisher):
    def __init__(self, sns_client: Any, topic_arn: str) -> None:
        self._sns = sns_client
        self._topic_arn = topic_arn

    def notify(self, event: DomainEvent) -> None:
        message = to_message(event)
        try:
            self._sns.publish(
                TopicArn=self._topic_arn,
                Message=json.dumps(message),
                MessageAttributes={
                    "schemaVersion": {"DataType": "String", "StringValue": event.schema_version},
                    "eventType": {"DataType": "String", "StringValue": event.type},
                },
            )
        except Exception as e:
            raise TechnicalError("ACC-500-003", "SNS publish failed", e) from e
