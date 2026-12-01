import asyncio
import base64

import grpc

from proto import hardware_pb2_grpc as pb_grpc

# Metadata a caller may send that the Hardware team's server understands.
FORWARDED_METADATA = ("idempotency-key",)


class HardwareGrpcClient:
    """Calls the Hardware team's server (hardware.v1).

    HardwareService calls carry our team's Basic credentials. AuthService calls carry
    the caller's own `authorization` entry (a Bearer token), and OpsService needs none.
    """

    def __init__(
        self,
        target: str,
        team: str,
        code: str,
        timeout: float = 15.0,
        use_tls: bool = True,
        channel=None,
    ):
        if not target.strip():
            raise ValueError("HARDWARE_GRPC_TARGET is required")
        if not team.strip() or not code.strip():
            raise ValueError("HARDWARE_TEAM and HARDWARE_TEAM_CODE are required")

        if channel is not None:
            self.channel = channel
        elif use_tls:
            self.channel = grpc.aio.secure_channel(target, grpc.ssl_channel_credentials())
        else:
            self.channel = grpc.aio.insecure_channel(target)

        token = base64.b64encode(f"{team}:{code}".encode()).decode()
        self.team_metadata = (("authorization", f"Basic {token}"),)
        self.timeout = timeout
        self.stubs = {
            "HardwareService": pb_grpc.HardwareServiceStub(self.channel),
            "AuthService": pb_grpc.AuthServiceStub(self.channel),
            "OpsService": pb_grpc.OpsServiceStub(self.channel),
        }

    async def call(self, service: str, method: str, request, metadata=()):
        """Send `request` unchanged to `service.method` upstream and return the response."""
        stub_method = getattr(self.stubs[service], method)
        if service == "HardwareService":
            metadata = (*self.team_metadata, *metadata)
        try:
            return await stub_method(request, metadata=metadata, timeout=self.timeout)
        except grpc.aio.AioRpcError as error:
            if error.code() != grpc.StatusCode.UNAVAILABLE or not _safe_to_resend(
                service, method, request, metadata
            ):
                raise
        # The contract says: on UNAVAILABLE, resend the same request_id.
        await asyncio.sleep(0.5)
        return await stub_method(request, metadata=metadata, timeout=self.timeout)

    async def close(self):
        await self.channel.close()


def _safe_to_resend(service, method, request, metadata):
    if service == "AuthService":
        # A resent Login could count twice towards the sign-in lockout.
        return method in ("GetAuthMethods", "Me")
    if method.startswith(("List", "Get")) or service == "OpsService":
        return True
    has_request_id = "request_id" in request.DESCRIPTOR.fields_by_name and request.HasField(
        "request_id"
    )
    return has_request_id or any(key == "idempotency-key" for key, _ in metadata)
