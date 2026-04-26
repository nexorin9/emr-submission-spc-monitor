"""统一数据加载接口模块"""
import warnings
from pathlib import Path
from typing import Dict, List, Callable, Optional

from ..models import SubmissionRecord
from .csv_loader import load_csv
from .excel_loader import load_excel
from .json_loader import load_json


# 文件扩展名到加载器的映射
_EXTENSION_LOADER_MAP: Dict[str, Callable] = {
    ".csv": load_csv,
    ".xlsx": load_excel,
    ".xls": load_excel,
    ".json": load_json,
    ".jsonl": load_json,
}


class DataLoaderFacade:
    """统一数据加载门面类"""

    @staticmethod
    def load(path: str) -> List[SubmissionRecord]:
        """
        加载数据文件，自动识别文件格式

        Args:
            path: 数据文件路径

        Returns:
            SubmissionRecord 列表
        """
        path_obj = Path(path)

        if not path_obj.exists():
            warnings.warn(f"文件不存在: {path}")
            return []

        suffix = path_obj.suffix.lower()
        if suffix not in _EXTENSION_LOADER_MAP:
            warnings.warn(f"不支持的文件格式: {suffix}，支持: {list(_EXTENSION_LOADER_MAP.keys())}")
            return []

        loader = _EXTENSION_LOADER_MAP[suffix]
        return loader(path)

    @staticmethod
    def load_directory(
        dir_path: str,
        pattern: str = "*.{csv,xlsx,xls,json,jsonl}"
    ) -> Dict[str, List[SubmissionRecord]]:
        """
        批量加载目录下所有匹配的数据文件

        Args:
            dir_path: 目录路径
            pattern: 文件匹配模式，支持 glob 语法

        Returns:
            文件名（不含扩展名）到记录列表的映射
        """
        dir_obj = Path(dir_path)

        if not dir_obj.exists():
            warnings.warn(f"目录不存在: {dir_path}")
            return {}

        if not dir_obj.is_dir():
            warnings.warn(f"路径不是目录: {dir_path}")
            return {}

        # 支持多种 pattern 格式
        if pattern.startswith("*."):
            # 扩展名列表格式：*.{csv,xlsx,xls,json,jsonl}
            import re
            # 提取花括号内的扩展名
            brace_match = re.search(r"\{([^}]+)\}", pattern)
            if brace_match:
                extensions = brace_match.group(1).split(",")
                patterns = [f"*.{ext.strip()}" for ext in extensions]
            else:
                # 单扩展名：*.csv
                ext = pattern[2:]
                patterns = [pattern]
        else:
            patterns = [pattern]

        result: Dict[str, List[SubmissionRecord]] = {}
        loaded_count = 0
        error_count = 0

        for p in patterns:
            for file_path in dir_obj.glob(p):
                if file_path.is_file():
                    try:
                        records = DataLoaderFacade.load(str(file_path))
                        # 使用文件名（不含扩展名）作为 key
                        key = file_path.stem
                        result[key] = records
                        loaded_count += 1
                    except Exception as e:
                        error_count += 1
                        warnings.warn(f"加载文件失败 {file_path}: {e}")

        if loaded_count == 0 and error_count > 0:
            warnings.warn(f"目录下未找到匹配的文件或加载失败: {dir_path}")

        return result


def create_loader(path: str) -> Callable[[str], List[SubmissionRecord]]:
    """
    创建针对特定文件的加载器

    Args:
        path: 数据文件路径

    Returns:
        对应的加载器函数
    """
    suffix = Path(path).suffix.lower()
    if suffix not in _EXTENSION_LOADER_MAP:
        raise ValueError(f"不支持的文件格式: {suffix}，支持: {list(_EXTENSION_LOADER_MAP.keys())}")
    return _EXTENSION_LOADER_MAP[suffix]


def get_supported_extensions() -> List[str]:
    """获取支持的文件扩展名列表"""
    return list(_EXTENSION_LOADER_MAP.keys())
