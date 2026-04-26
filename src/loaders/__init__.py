"""数据加载器模块"""
from .csv_loader import load_csv
from .excel_loader import load_excel
from .json_loader import load_json
from .loader_facade import DataLoaderFacade, create_loader, get_supported_extensions

__all__ = [
    "load_csv",
    "load_excel",
    "load_json",
    "DataLoaderFacade",
    "create_loader",
    "get_supported_extensions",
]
