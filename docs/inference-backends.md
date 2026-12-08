# Inference backends

## Default: GigaChat 4 via RustingStrata

The default translation profile (`VT_MT_PROFILE=gigachat`) uses [RustingStrata](https://github.com/RustingStudio/RustingStrata) 1.8.0. It loads the GigaChat 4 37B-A4B GGUF file and serves an OpenAI-compatible API on localhost.

- CUDA: Volta (sm_70), Turing (sm_75), Ampere and newer (sm_80+). Kernels are compiled for the installed GPU with NVRTC on the first run and cached.
- Vulkan: used automatically when CUDA/NVRTC is unavailable. GigaAM itself requires a PyTorch-supported NVIDIA GPU (RTX 20/30/40 or newer).
- MoE experts that do not fit in VRAM run on the CPU, so 8 GB cards can work with enough system RAM (slower than 12 GB+).
- The binary is downloaded by `install.bat` into `strata/rustingstrata.exe`.

RustingStrata is distributed under the RustingStrata License 1.0; see the upstream repository.

## Optional: Hy-MT3 via llama.cpp

`VT_MT_PROFILE=hy-mt3` uses Hy-MT3-30B-A3B through llama.cpp. The GigaChat 4 architecture (`gigachat4`) is not supported by stock llama.cpp releases; the release asset `llama-gigachat-cuda13-win64.zip` is built from PR #32767 and includes CUDA 13.5 kernels for sm_120a. This fallback is intended for RTX 50-series GPUs. The default backend above is the path for older GPUs.
