class CommonConstant:
    """常用常量。"""

    # 域名相关
    HTTP = "http://"
    HTTPS = "https://"

    # 系统标识
    YES = "Y"
    NO = "N"

    # 唯一性校验
    UNIQUE = True
    NOT_UNIQUE = False


# API 日期 / 时间 / 日期时间统一展示（validator、jsonable_response_content、文档约定一致）
DATE_DISPLAY_FMT = "%Y-%m-%d"
TIME_DISPLAY_FMT = "%H:%M:%S"
DATETIME_DISPLAY_FMT = "%Y-%m-%d %H:%M:%S"
