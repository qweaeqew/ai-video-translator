# Changelog

[English below](#english)

## 1.1.0 — 2026-12-09

- GigaChat 4 37B-A4B теперь работает через **RustingStrata**.
- Удалены llama.cpp и Hy-MT3 — остался один backend и одна модель перевода.
- Поддержка видеокарт младше RTX 50: CUDA через NVRTC на RTX 20/30/40 и новее, Vulkan-фолбэк.
- Выгрузка экспертов в RAM для карт от 8 ГБ VRAM.
- Субтитры по умолчанию встраиваются отдельной переключаемой дорожкой (MP4/MKV), без прожига.
- Установщик скачивает только RustingStrata.
- Обновлена документация на русском и английском.

## 1.0.0 — 2026-12-08

- Первый публичный релиз.
- GigaAM-Multilingual-v2 ASR, GigaChat 4 37B-A4B, GUI и CLI.
- Пользовательские словари, SRT/VTT/ASS, soft-субтитры.

---

## English

### 1.1.0 — 2026-12-09

- GigaChat 4 37B-A4B now runs on **RustingStrata**.
- llama.cpp and Hy-MT3 were removed — one backend and one translation model remain.
- Support for pre-RTX-50 GPUs: CUDA via NVRTC on RTX 20/30/40 and newer, Vulkan fallback.
- MoE expert offloading to RAM works on cards from 8 GB VRAM.
- Subtitles are embedded as a separate selectable track (MP4/MKV) by default, without burn-in.
- The installer downloads RustingStrata only.
- Russian and English documentation updated.

### 1.0.0 — 2026-12-08

- First public release.
- GigaAM-Multilingual-v2 ASR, GigaChat 4 37B-A4B, GUI and CLI.
- Custom glossaries, SRT/VTT/ASS, soft subtitles.
