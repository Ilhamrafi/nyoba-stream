# 🎬 RTSP to HLS Converter API

Coba implementasi Low-Latency HLS (LL-HLS) menggunakan FastAPI untuk mengkonversi stream RTSP dari IP camera menjadi format HLS.

## ✨ Fungsionalitas Sistem

✅ **Konversi RTSP → LL-HLS** - Transformasi stream RTSP ke format Low-Latency HLS dengan dukungan partial segments dan blocking playlist untuk streaming real-time  
✅ **API REST** - Control penuh melalui HTTP endpoints dengan update status real-time  
✅ **Low-Latency Streaming** - Optimasi delay minimal 2-4 detik menggunakan EXT-X-PROGRAM-DATE-TIME dan preload hints  
✅ **Hardware Efficient** - Preset ultrafast dengan tune zerolatency untuk konsumsi CPU minimal  
✅ **Error Handling** - Comprehensive error handling untuk koneksi RTSP, proses ffmpeg, dan validasi input  

---

## 🚀 Quick Start

Panduan untuk menjalankan sistem konversi RTSP ke Low-Latency HLS.

### 1️⃣ Instalasi Dependencies

```bash
# Install Python packages
pip install fastapi uvicorn httpx pathlib python-dotenv

# Install FFmpeg
# Ubuntu/Debian
sudo apt-get update && sudo apt-get install ffmpeg

# Windows (via Chocolatey)
choco install ffmpeg

# macOS
brew install ffmpeg

# Verifikasi instalasi
ffmpeg -version
```

### 2️⃣ Konfigurasi Dasar

Set environment variable untuk RTSP URL:

```bash
export RTSP_URL="rtsp://username:password@camera-ip:554/stream"
```

Atau buat file `.env`:

```bash
# .env
RTSP_URL=rtsp://admin:password@192.168.1.100/Streaming/Channels/101
STREAM_DIR=./streams
```

### 3️⃣ Menjalankan Sistem

```bash
# Mode development (dengan auto-reload)
uvicorn app:app --reload --host 0.0.0.0 --port 8000

# Mode production
uvicorn app:app --host 0.0.0.0 --port 8000 --workers 2
```

Server akan berjalan di: `http://localhost:8000`

### 4️⃣ Mengakses Stream

1. **Start streaming**:
   ```bash
   curl -X POST http://localhost:8000/api/start-stream
   ```

2. **Cek status stream**:
   ```bash
   curl http://localhost:8000/api/stream-status
   ```

3. **Akses HLS stream**:
   - Playlist: `http://localhost:8000/streams/stream.m3u8`
   - Gunakan halaman streaming: `http://localhost:8000/static/streaming.html`
   - Atau VLC/browser dengan HLS player

4. **Stop streaming**:
   ```bash
   curl -X POST http://localhost:8000/api/stop-stream
   ```

### ⚙️ Konfigurasi Lanjutan

Parameter default dalam `app.py`:

```python
HLS_FULL_SEGMENT_TIME = 2  # Durasi segment (detik)
HLS_LIST_SIZE = 2          # Jumlah segment dalam playlist
STREAM_TIMEOUT = 30         # Timeout stream (detik)
```

### ⚠️ Troubleshooting Cepat

- **FFmpeg tidak ditemukan**: Pastikan FFmpeg terinstall dan di PATH
- **RTSP gagal**: Periksa IP kamera, port 554 terbuka, credentials benar
- **Stream tidak muncul**: Tunggu 2-4 detik untuk segment pertama (monitoring otomatis setiap 5 detik)
- **Process crash**: Cek logs untuk error ffmpeg

---

## 📚 References

- **LL-HLS**: 
  - https://developer.apple.com/documentation/http-live-streaming/enabling-low-latency-http-live-streaming-hls
  - https://docs.aws.amazon.com/mediapackage/latest/userguide/hls-overview.html#:~:text=LL%2DHLS%20extends%20the%20standard%20HLS%20protocol%20with%20additional%20tags,the%20player%20about%20upcoming%20content.
  - https://medium.com/@OvenMediaEngine/low-latency-hls-the-era-of-flexible-low-latency-streaming-ec675aa61378
- **FFmpeg Docs**: https://ffmpeg.org/documentation.html
- **FastAPI**: https://fastapi.tiangolo.com/
- **Hikvision RTSP**: https://www.hikvision.com/

---