"""业务异常：由全局异常处理器统一转换为响应信封。"""


class AppError(Exception):
    """携带 HTTP 状态码与业务错误码的可预期异常。"""

    def __init__(self, status_code: int, code: str, message: str, data=None):
        self.status_code = status_code
        self.code = code
        self.message = message
        self.data = data
        super().__init__(message)