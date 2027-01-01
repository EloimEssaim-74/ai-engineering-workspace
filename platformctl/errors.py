class PlatformError(Exception):
    """可预期的用户或环境错误；CLI 转为非零退出码与中文提示。"""
