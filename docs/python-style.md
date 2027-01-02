# Python 函数约定

新增业务函数采用多行签名、参数和返回值类型标注。可选运行参数使用 `*` 设为关键字参数。文档字符串包含简短说明、Args 和 Returns；无参数函数省略 Args。

```python
async def request_provider(
    provider: ProviderConfig,
    secret: str,
    *,
    model_name: str | None = None,
    timeout: float = 30,
    max_retries: int = 0,
) -> dict:
    """List models or check model connectivity.

    Args:
        provider (ProviderConfig): Provider endpoint and protocol.
        secret (str): Credential from the OS vault.
        model_name (str | None): Model to check, or None for discovery.
        timeout (float): Request timeout in seconds.
        max_retries (int): Number of connection retries.

    Returns:
        dict: Provider JSON response.
    """
```
