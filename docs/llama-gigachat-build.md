# GigaChat 4 support in llama.cpp

The stock llama.cpp release does not load the `gigachat4` architecture. This project needs a build from PR #32767.

Build used in the release asset:

- PR: https://github.com/ggml-org/llama.cpp/pull/32767
- branch commit: `b7d68b6eb1ff1d08226c0a60f5e3d2d54c83d5aa`
- compiler: MSVC 19.29 (Visual Studio 2019 Build Tools)
- CUDA: 13.5, `CMAKE_CUDA_ARCHITECTURES=120a`
- embedded web UI: disabled (API server only)

The build is distributed as a GitHub Release asset (`llama-gigachat-cuda13-win64.zip`) and extracted into `llama/` by `install.bat`.

CUDA runtime DLLs (`cudart64_13.dll`, `cublas64_13.dll`, `cublasLt64_13.dll`) are included.
