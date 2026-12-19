"""
Ingestion pipeline - Connectors, Parsers, Job Processing
"""

from whatsapp_sync.ingestion.base import BaseConnector, ConnectorResult
from whatsapp_sync.ingestion.whatsapp_export import WhatsAppExportConnector
from whatsapp_sync.ingestion.manager import IngestionManager

__all__ = [
    "BaseConnector",
    "ConnectorResult",
    "WhatsAppExportConnector",
    "IngestionManager",
]
