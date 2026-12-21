"""Doctor checks, one module per check id."""

from edgekit.checks import (
    docker_runtime,
    numpy_compat,
    opencv_cuda,
    torch_cuda,
    trt_engine,
)

# `--target host` runs only docker_runtime (the base system has no PyTorch, OpenCV or
# TensorRT by design); container targets run the other four.
HOST_CHECKS = [docker_runtime]
CONTAINER_CHECKS = [torch_cuda, opencv_cuda, numpy_compat, trt_engine]

__all__ = ["CONTAINER_CHECKS", "HOST_CHECKS"]
