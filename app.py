# app.py
"""
Aplikasi FastAPI untuk konversi stream RTSP ke format HLS.

Fitur utama:
- Menangkap stream RTSP dari IP camera
- Mengkonversi ke format HLS menggunakan ffmpeg
- Menyediakan API untuk mengontrol streaming
- Serving HLS playlist dan segment files
"""

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from rtsp_to_hls import RTSPToHLSConverter
import os
import subprocess
import time
from pathlib import Path
from typing import Optional
import asyncio
import logging
from dotenv import load_dotenv

# Load environment variables dari .env file
load_dotenv()

# Konfigurasi logging untuk debugging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Inisialisasi FastAPI app
app = FastAPI(
    title="RTSP to HLS Converter API",
    version="1.0.0",
    description="API untuk konversi RTSP streaming ke format HLS"
)

# Konfigurasi CORS - Ubah allow_origins untuk production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Ubah menjadi domain spesifik untuk production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============ KONFIGURASI ============
# URL RTSP camera (dapat diganti via environment variable)
# Support untuk authentication: rtsp://username:password@host:port/path
RTSP_URL = os.getenv("RTSP_URL")

# Direktori output HLS streams
STREAM_DIR = Path(os.getenv("STREAM_DIR", "./streams"))
STREAM_DIR.mkdir(exist_ok=True)

# Durasi masing-masing HLS segment (detik)
HLS_FULL_SEGMENT_TIME = 2

# Jumlah maksimal segment yang disimpan dalam playlist
HLS_LIST_SIZE = 2

# Durasi toleransi untuk menganggap stream masih aktif (detik)
STREAM_TIMEOUT = 30

# ============ GLOBAL STATE ============
# CATATAN: Global state ini berpotensi race condition untuk concurrent requests
# Untuk production, gunakan database atau cache (Redis) sebagai ganti
is_converting = False
conversion_process = None


class RTSPToHLSConverterApp:
    """
    Wrapper untuk RTSPToHLSConverter dengan integrasi FastAPI.
    
    Menambahkan:
    - Global state management (is_converting flag)
    - Error handling dengan HTTPException
    - Integrasi dengan async endpoint
    """
    
    def __init__(self, rtsp_url: str, output_dir: Path):
        self.converter = RTSPToHLSConverter(rtsp_url, output_dir)
        self.hls_full_segment_time = HLS_FULL_SEGMENT_TIME
        self.hls_list_size = HLS_LIST_SIZE
        
    async def start_conversion_async(self):
        """Wrapper async untuk start_conversion."""
        global is_converting, conversion_process
        
        try:
            if is_converting:
                raise HTTPException(
                    status_code=400,
                    detail="Konversi stream sedang berjalan, hentikan terlebih dahulu"
                )
            
            logger.info("Starting RTSP to HLS conversion")
            process = self.converter.start_conversion(
                self.hls_full_segment_time,
                self.hls_list_size
            )
            is_converting = True
            conversion_process = process
            return process
            
        except HTTPException:
            # Re-raise HTTP exceptions as-is
            raise
        except RuntimeError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except FileNotFoundError:
            raise HTTPException(
                status_code=500,
                detail="ffmpeg tidak terinstall. Install via: apt-get install ffmpeg"
            )
        except Exception as e:
            logger.error(f"Error: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    def stop_conversion_app(self):
        """Wrapper untuk stop_conversion dengan state management."""
        global is_converting, conversion_process
        try:
            logger.info("Stopping RTSP to HLS conversion")
            self.converter.stop_conversion()
            is_converting = False
            conversion_process = None
        except Exception as e:
            logger.error(f"Error stopping: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    def get_conversion_status(self) -> bool:
        """Get status apakah conversion masih running."""
        return self.converter.is_running()


# ============ INISIALISASI ============
# Inisialisasi converter wrapper
converter_app = RTSPToHLSConverterApp(RTSP_URL, STREAM_DIR)


# ============ API ROUTES ============

@app.get("/")
async def root():
    """
    Endpoint root untuk pengecekan API status.
    
    Returns:
        dict: Informasi API (title, version)
    """
    return {
        "message": "RTSP to HLS Converter API",
        "version": "1.0.0"
    }


@app.post("/api/start-stream")
async def start_stream(background_tasks: BackgroundTasks):
    """
    Memulai konversi stream RTSP ke HLS.
    
    Operasi:
        1. Trigger start_conversion pada converter
        2. Register background task untuk monitoring proses
        3. Return info stream yang bisa diakses
        
    Query Parameters: Tidak ada
    
    Returns:
        dict: Status start, URL HLS stream, dan PID proses
        
    Raises:
        HTTPException: Jika konversi sudah running atau ffmpeg error
        
    Contoh Response:
        {
            "status": "success",
            "message": "Stream conversion started",
            "hls_url": "/streams/stream.m3u8",
            "process_id": 12345
        }
    """
    try:
        logger.info("API request: START STREAM")
        
        # Trigger konversi
        process = await converter_app.start_conversion_async()
        
        # Monitor proses di background (monitoring stderr ffmpeg)
        background_tasks.add_task(monitor_conversion_process)
        
        return {
            "status": "success",
            "message": "Stream conversion started",
            "hls_url": "/streams/stream.m3u8",
            "process_id": process.pid if process else None
        }
        
    except HTTPException as he:
        logger.error(f"HTTP Exception: {he.detail}")
        raise he
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/stop-stream")
async def stop_stream():
    """
    Menghentikan konversi stream RTSP ke HLS.
    
    Returns:
        dict: Status konfirmasi stop
        
    Raises:
        HTTPException: Jika terjadi error saat terminate process
    """
    try:
        logger.info("API request: STOP STREAM")
        
        converter_app.stop_conversion_app()
        
        return {
            "status": "success",
            "message": "Stream conversion stopped"
        }
    except Exception as e:
        logger.error(f"Error stopping stream: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/stream-status")
async def stream_status():
    """
    Mengecek status stream dan ketersediaan HLS.
    
    Logika:
        - Cek file m3u8 ada atau tidak
        - Hitung umur file (age) dalam detik
        - Anggap stream available jika m3u8 berumur < STREAM_TIMEOUT detik
        
    Returns:
        dict: Status converting, availability, URL, dan file age
        
    Response fields:
        - is_converting: Boolean flag proses ffmpeg running
        - is_available: Boolean apakah stream siap konsumsi
        - hls_url: URL endpoint m3u8 (atau None jika tidak available)
        - file_age_seconds: Umur file m3u8 dalam detik
        - process_running: Boolean proses ffmpeg handle masih ada
    """
    m3u8_path = STREAM_DIR / "stream.m3u8"
    
    is_available = False
    file_age = None
    
    # Cek keberadaan dan kesegaran file m3u8
    if m3u8_path.exists():
        file_age = time.time() - m3u8_path.stat().st_mtime
        # Stream dianggap available jika file m3u8 masih fresh
        is_available = file_age < STREAM_TIMEOUT
        logger.debug(f"M3u8 file age: {file_age:.1f} detik, available: {is_available}")
    else:
        logger.debug("File m3u8 belum exist")
    
    return {
        "is_converting": is_converting,
        "is_available": is_available,
        "hls_url": "/streams/stream.m3u8" if is_available else None,
        "file_age_seconds": round(file_age, 2) if file_age else None,
        "process_running": conversion_process is not None
    }


@app.get("/streams/{filename}")
async def serve_stream_file(filename: str):
    """
    Serving HLS playlist (.m3u8) dan segment files (.ts).
    
    Logika:
        - Validasi path untuk security (prevent directory traversal)
        - Tentukan MIME type berdasarkan ekstensi file
        - Set cache headers untuk HLS compatibility
        
    Args:
        filename: Nama file m3u8 atau segment (contoh: stream.m3u8, segment001.ts)
        
    Returns:
        FileResponse: File dengan MIME type dan cache headers yang sesuai
        
    Raises:
        HTTPException 404: Jika file tidak ditemukan
        
    Catatan Security:
        - Path validation dilakukan dengan resolved path check
        - Hanya file di STREAM_DIR yang bisa diakses
    """
    file_path = STREAM_DIR / filename
    
    # Security: Validasi path untuk prevent directory traversal
    try:
        file_path = file_path.resolve()
        stream_dir_resolved = STREAM_DIR.resolve()
        
        # Use is_relative_to untuk strict path validation (Python 3.9+)
        # Fallback untuk Python < 3.9
        if hasattr(file_path, 'is_relative_to'):
            if not file_path.is_relative_to(stream_dir_resolved):
                logger.warning(f"Directory traversal attempt detected: {filename}")
                raise HTTPException(status_code=403, detail="Access denied")
        else:
            # Fallback: gunakan try/relative_to
            try:
                file_path.relative_to(stream_dir_resolved)
            except ValueError:
                logger.warning(f"Directory traversal attempt detected: {filename}")
                raise HTTPException(status_code=403, detail="Access denied")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Path validation error: {str(e)}")
        raise HTTPException(status_code=403, detail="Invalid path")
    
    # Cek keberadaan file
    if not file_path.exists():
        logger.warning(f"File not found: {filename}")
        raise HTTPException(status_code=404, detail="Stream file not found")
    
    # Tentukan MIME type berdasarkan ekstensi
    if filename.endswith('.m3u8'):
        media_type = 'application/vnd.apple.mpegurl'
    elif filename.endswith('.ts'):
        media_type = 'video/mp2t'
    else:
        media_type = 'application/octet-stream'
    
    logger.debug(f"Serving file: {filename}, MIME: {media_type}")
    
    # Set cache headers untuk HLS player compatibility
    return FileResponse(
        file_path,
        media_type=media_type,
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )


@app.get("/api/stream-info")
async def get_stream_info():
    """
    Mendapatkan informasi detail tentang stream HLS yang sedang berjalan.
    
    Operasi:
        1. Baca file m3u8 playlist
        2. Parse dan hitung jumlah segment tersedia
        3. Kembalikan metadata stream
        
    Returns:
        dict: Konten m3u8, jumlah segment, ukuran file, timestamp modifikasi
        
    Raises:
        HTTPException: Jika stream tidak tersedia atau error read file
        
    Response fields:
        - playlist_content: Raw content dari file m3u8
        - total_segments: Jumlah segment .ts yang tersedia
        - available_segments: List nama segment files
        - file_size: Ukuran file m3u8 dalam bytes
        - last_modified: Unix timestamp modifikasi terakhir
    """
    m3u8_path = STREAM_DIR / "stream.m3u8"
    
    if not m3u8_path.exists():
        logger.warning("Stream info requested tapi m3u8 tidak ada")
        return {
            "error": "Stream not available",
            "message": "Mulai stream terlebih dahulu dengan POST /api/start-stream"
        }
    
    try:
        # Baca file m3u8
        with open(m3u8_path, 'r') as f:
            playlist_content = f.read()
        
        # Parse dan hitung segment files
        segments = [line for line in playlist_content.split('\n') if line.endswith('.ts')]
        
        logger.info(f"Stream info: {len(segments)} segments tersedia")
        
        return {
            "playlist_content": playlist_content,
            "total_segments": len(segments),
            "available_segments": segments,
            "file_size": m3u8_path.stat().st_size,
            "last_modified": m3u8_path.stat().st_mtime
        }
        
    except Exception as e:
        logger.error(f"Error reading stream info: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Error reading stream info: {str(e)}"
        )


async def monitor_conversion_process():
    """
    Background task untuk monitoring proses ffmpeg dan error handling.
    
    Operasi:
        1. Loop cek status proses ffmpeg setiap 5 detik
        2. Monitor stderr untuk error messages
        3. Update global flag jika proses terminate
        
    Catatan:
        - Fungsi ini berjalan di background (async)
        - Hentikan loop jika is_converting = False atau process terminated
        - Perlu improvement: currently tidak fully monitor stderr output
    """
    global conversion_process, is_converting
    
    check_interval = 5  # Interval monitoring dalam detik
    consecutive_errors = 0
    max_consecutive_errors = 3
    
    logger.info("Monitor process dimulai")
    
    while is_converting and conversion_process:
        try:
            await asyncio.sleep(check_interval)
            
            # Cek apakah proses masih berjalan
            poll_result = conversion_process.poll()
            
            if poll_result is not None:
                # Proses telah terminate
                logger.warning(f"Proses ffmpeg terminated dengan return code: {poll_result}")
                is_converting = False
                break
            
            # Reset counter error jika proses masih OK
            consecutive_errors = 0
            
        except Exception as e:
            consecutive_errors += 1
            logger.error(f"Error dalam monitor loop ({consecutive_errors}): {str(e)}")
            
            if consecutive_errors >= max_consecutive_errors:
                logger.error("Terlalu banyak error dalam monitor, stop monitoring")
                is_converting = False
                break
    
    logger.info("Monitor process selesai")


@app.on_event("shutdown")
async def shutdown_event():
    """
    Event handler untuk cleanup saat application shutdown.
    
    Operasi:
        1. Terminasi proses ffmpeg
        2. OPTIONAL: Clean up stream files (dikomentar untuk safety)
        
    Catatan:
        - Cleanup files dikomentar karena terlalu aggressive
        - Disable jika ingin preserve stream files setelah shutdown
    """
    logger.info("Application shutdown, melakukan cleanup...")
    
    try:
        # Stop conversion process
        converter_app.stop_conversion_app()
        logger.info("Proses ffmpeg dihentikan")
        
    except Exception as e:
        logger.error(f"Error stopping converter: {str(e)}")
    
    # CATATAN: Cleanup files ini disabled untuk safety
    # Uncomment hanya jika ingin auto-delete stream files pada shutdown
    # try:
    #     import shutil
    #     if STREAM_DIR.exists():
    #         shutil.rmtree(STREAM_DIR)
    #         logger.info(f"Stream directory cleared: {STREAM_DIR}")
    # except Exception as e:
    #     logger.error(f"Error cleaning up stream directory: {e}")


# ============ STATIC FILES ============
# Mount static files untuk web UI development
app.mount("/static", StaticFiles(directory="static"), name="static")