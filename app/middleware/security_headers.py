from starlette.types import ASGIApp, Message, Receive, Scope, Send
from app.core.security import get_security_headers


class SecurityHeadersMiddleware:
    """
    Adds security-related HTTP response headers.

    This pure ASGI middleware applies headers to normal HTTP responses
    and responses generated inside the application's exception middleware.

    Unhandled exceptions are converted into responses by Starlette's
    outer ServerErrorMiddleware, so those responses must receive
    security headers from the exception response builder.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:

        # Only modify HTTP responses.
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message: Message) -> None:

            if message["type"] == "http.response.start":

                headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() not in {
                        b"x-content-type-options",
                        b"x-frame-options",
                        b"referrer-policy",
                        b"permissions-policy",
                        b"strict-transport-security",
                    }
                ]

                security_headers = get_security_headers(
                    scope.get("scheme", "http")
                )

                headers.extend(
                    (name.lower().encode("latin-1"), value.encode("latin-1"))
                    for name, value in security_headers.items()
                )

                message["headers"] = headers

            await send(message)

        await self.app(scope, receive, send_with_security_headers)