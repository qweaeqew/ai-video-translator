# Changelog

[English below](#english)

## 1.1.0 — 2026-12-09

- GigaChat 4 37B-A4B теперь работает через **RustingStrata**, а не через llama.cpp.
- Поддержка видеокарт младше RTX 50: CUDA через NVRTC на RTX 20/30/40 и новее, Vulkan-фолбэк.
- Выгрузка экспертов в RAM для карт от 8 ГБ VRAM.
- Субтитры по умолчанию встраиваются отдельной переключаемой дорожкой (MP4/MKV), без прожига.
- Hy-MT3 остаётся опциональным fallback через llama.cpp (`VT_MT_PROFILE=hy-mt3`).
- Установщик скачивает RustingStrata и совместимый llama.cpp автоматически.
- Обновлена документация на русском и английском.

## 1.0.0 — 2026-12-08

- Первый публичный релиз.
- GigaAM-Multilingual-v2 ASR, GigaChat 4 37B-A4B, GUI и CLI.
- Пользовательские словари, SRT/VTT/ASS, soft-субтитры.

---

## English

### 1.1.0 — 2026-12-09

- GigaChat 4 37B-A4B now runs on **RustingStrata** instead of llama.cpp.
- Support for pre-RTX-50 GPUs: CUDA via NVRTC on RTX 20/30/40 and newer, Vulkan fallback.
- MoE expert offloading to RAM works on cards from 8 GB VRAM.
- Subtitles are embedded as a separate selectable track (MP4/MKV) by default, without burn-in.
- Hy-MT3 remains an optional llama.cpp fallback (`VT_MT_PROFILE=hy-mt3`).
- The installer downloads RustingStrata and the compatible llama.cpp build automatically.
- Russian and English documentation updated.

### 1.0.0 — 2026-12-08

- First public release.
- GigaAM-Multilingual-v2 ASR, GigaChat 4 37B-A4B, GUI and CLI.
- Custom glossaries, SRT/VTT/ASS, soft subtitles.
