"""The BFF's hardware.v1 services.

The BFF serves the Hardware team's contract unchanged (bff/proto/hardware.proto), so every
RPC is forwarded as is. Method lists come from the proto, so a new RPC in the contract is
served as soon as the stubs are regenerated.
"""

import grpc

from proto import hardware_pb2 as pb
from proto import hardware_pb2_grpc as pb_grpc

from .grpc_client import FORWARDED_METADATA


class _Forwarder:
    SERVICE = ""

    def __init__(self, client):
        self.client = client

    def _metadata(self, context):
        return tuple(
            (key, value)
            for key, value in context.invocation_metadata() or ()
            if key in FORWARDED_METADATA
        )

    async def _forward(self, method, request, context):
        try:
            return await self.client.call(
                self.SERVICE, method, request, self._metadata(context)
            )
        except grpc.aio.AioRpcError as error:
            await self._abort(context, error)

    async def _abort(self, context, error):
        await context.abort(error.code(), error.details() or "Hardware service request failed")


class HardwareService(_Forwarder, pb_grpc.HardwareServiceServicer):
    SERVICE = "HardwareService"

    async def _abort(self, context, error):
        if error.code() == grpc.StatusCode.UNAUTHENTICATED:
            # Our team code is wrong or expired: the caller cannot fix that.
            await context.abort(
                grpc.StatusCode.INTERNAL,
                "The Hardware service rejected our team credentials",
            )
        await super()._abort(context, error)


class AuthService(_Forwarder, pb_grpc.AuthServiceServicer):
    SERVICE = "AuthService"

    def _metadata(self, context):
        # Logout and Me need the caller's own Bearer token.
        return tuple(
            (key, value)
            for key, value in context.invocation_metadata() or ()
            if key == "authorization"
        )


class OpsService(_Forwarder, pb_grpc.OpsServiceServicer):
    SERVICE = "OpsService"


def _passthrough(name):
    async def method(self, request, context):
        return await self._forward(name, request, context)

    method.__name__ = name
    return method


for _cls in (HardwareService, AuthService, OpsService):
    for _method in pb.DESCRIPTOR.services_by_name[_cls.SERVICE].methods:
        setattr(_cls, _method.name, _passthrough(_method.name))


def add_hardware_services(server, client):
    pb_grpc.add_HardwareServiceServicer_to_server(HardwareService(client), server)
    pb_grpc.add_AuthServiceServicer_to_server(AuthService(client), server)
    pb_grpc.add_OpsServiceServicer_to_server(OpsService(client), server)
