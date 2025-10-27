"""
ETL Connectors package
"""

from .base import BaseConnector
from .snowflake import SnowflakeConnector
from .bigquery import BigQueryConnector
from .redshift import RedshiftConnector
from .s3 import S3Connector
from .postgres import PostgresConnector

def get_connector(connector_type: str) -> BaseConnector:
    """Get connector instance by type"""
    
    connectors = {
        'snowflake': SnowflakeConnector,
        'bigquery': BigQueryConnector,
        'redshift': RedshiftConnector,
        's3': S3Connector,
        'postgres': PostgresConnector
    }
    
    if connector_type not in connectors:
        raise ValueError(f"Unsupported connector type: {connector_type}")
    
    return connectors[connector_type]()

__all__ = [
    'BaseConnector',
    'SnowflakeConnector',
    'BigQueryConnector', 
    'RedshiftConnector',
    'S3Connector',
    'PostgresConnector',
    'get_connector'
]
