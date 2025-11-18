"""
Modul untuk mengolah konversi RTSP stream ke format HLS menggunakan ffmpeg.

Class:
    RTSPToHLSConverter: Manager untuk proses konversi RTSP -> HLS
"""

import subprocess
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class RTSPToHLSConverter:
    """
    Manager untuk konversi RTSP stream ke format HLS menggunakan ffmpeg.
    
    Attributes:
        rtsp_url: URL stream RTSP dari camera
        output_dir: Direktori untuk output HLS files (playlist .m3u8 dan segment .ts)
        process: Handle subprocess ffmpeg yang sedang berjalan
    """
    
    def __init__(self, rtsp_url: str, output_dir: Path):
        """
        Initialize converter.
        
        Args:
            rtsp_url: URL RTSP stream (contoh: rtsp://192.168.1.1:554/stream)
            output_dir: Path object untuk direktori output HLS files
        """
        self.rtsp_url = rtsp_url
        self.output_dir = output_dir
        self.output_dir.mkdir(exist_ok=True, parents=True)
        self.process = None
        logger.info(f"Converter initialized: {rtsp_url}")
    
    def start_conversion(self, hls_full_segment_time: int = 2, hls_list_size: int = 2) -> subprocess.Popen:
        """
        Start ffmpeg process untuk konversi RTSP ke HLS.
        
        Args:
            hls_full_segment_time: Durasi setiap segment HLS dalam detik
            hls_list_size: Jumlah maksimal segment yang disimpan dalam playlist
            
        Returns:
            subprocess.Popen: Process object ffmpeg yang sedang berjalan
            
        Raises:
            FileNotFoundError: Jika ffmpeg tidak terinstall
            RuntimeError: Jika conversion sudah running
        """
        if self.process and self.process.poll() is None:
            raise RuntimeError("Conversion sudah berjalan")
        
        hls_output = "stream.m3u8"
        segments = "segment%03d.m4s"
        
        ffmpeg_cmd = [
            'ffmpeg',

            # --- Input RTSP ---
            '-fflags', 'nobuffer', # Non aktifkan buffer untuk input stream (real-time)
            '-rtsp_transport', 'tcp', # Gunakan TCP untuk RTSP 
            '-i', self.rtsp_url, # Input RTSP URL langsung

            # ===================================================================
            # OPSI CODEC VIDEO: CLEAN STREAM
            # ===================================================================

            # --- Stream clean (Default) ---
            '-c:v', 'libx264', # Gunakan codec H.264 via libx264 (proses re-encode CPU)
            '-b:v', '2M', # Bitrate video target
            '-preset', 'ultrafast', # Preset encoding untuk latensi rendah
            '-force_key_frames', f"expr:gte(t,n_forced*{hls_full_segment_time})", # Paksa keyframe setiap segment
            '-an', # Non aktifkan audio (jika tidak diperlukan)

            # --- Output HLS (Mode LL-HLS - Latensi Rendah) ---
            '-f', 'hls', # Format output HLS
            '-lhls', '1', # Aktifkan Low-Latency HLS mode (LL-HLS)
            '-hls_time', str(hls_full_segment_time), # Durasi setiap segment HLS dalam detik (default: 6 detik)
            '-hls_segment_type', 'fmp4', # Gunakan segment type fMP4 untuk LL-HLS
            '-hls_flags', 'delete_segments+append_list+omit_endlist', # Opsi HLS untuk latensi rendah (dihapus otomatis, append list, tanpa endlist)
            '-hls_list_size', str(hls_list_size), # Jumlah maksimal segment dalam playlist (default: 4)
            '-hls_segment_filename', str(segments), # Template nama file segment HLS (contoh: segment001.ts, segment002.ts, ...)
            '-hls_fmp4_init_filename', "init.mp4", # Nama file init segment fMP4
            '-start_number', '0', # Mulai penomoran segment dari 0
            
            '-loglevel', 'verbose', # Set log level ke verbose untuk debugging
            '-y', # Overwrite output files tanpa konfirmasi
            str(hls_output)
        ]

        # (Asumsi variabel 'width', 'height', 'fps', 'hls_output', 'segments' sudah ada)
        # hls_full_segment_time = 6
        # hls_list_size = 4

        # ffmpeg_cmd_ai = [
        #     'ffmpeg',
            
        #     # --- Input (Dari Python via 'stdin' - Optimasi Low-Latency) ---
        #     '-fflags', 'nobuffer',    # BARU: Proses data input segera
        #     '-rtbufsize', '0',       # BARU: Buffer input 0 (aman untuk stdin)
        #     '-f', 'rawvideo',
        #     '-vcodec', 'rawvideo',
        #     '-pix_fmt', 'bgr24',
        #     '-s', f"{width}x{height}",
        #     '-r', str(fps),
        #     '-i', '-',

            # ===================================================================
            # OPSI CODEC VIDEO: AI STREAM "BURN-IN" (Optimal, Latensi Rendah)
            # ===================================================================

        #     # --- Codec (Re-encode via CPU, Kualitas & Latensi Terkendali) ---
        #     '-c:v', 'libx264',
        #     '-preset', 'veryfast',
        #     '-tune', 'zerolatency',
        #     '-crf', '23',
        #     '-maxrate', '2M',
        #     '-bufsize', '4M',
        #     '-sc_threshold', '0',    # BARU: Nonaktifkan deteksi 'scene change'
        #     '-g', str(int(fps * 2)),
        #     '-an',
            
        #     # --- Output HLS (Latensi Rendah) ---
        #     '-f', 'hls',
        #     '-hls_time', str(hls_full_segment_time),
        #     '-hls_list_size', str(hls_list_size),
        #     '-hls_flags', 'delete_segments+append_list+omit_endlist',
        #     '-hls_segment_filename', str(segments),
        #     '-start_number', '0',      # BARU: Mulai penomoran dari 0

        #     '-loglevel', 'warning',
        #     '-y',
        #     str(hls_output)
        # ]

        
        try:
            logger.info("Starting ffmpeg conversion")
            
            # Log file untuk ffmpeg output (avoid PIPE deadlock)
            log_file = self.output_dir / "ffmpeg.log"
            
            with open(log_file, 'w') as logf:
                self.process = subprocess.Popen(
                    ffmpeg_cmd,
                    stdout=logf,
                    stderr=logf,
                    universal_newlines=True,
                    cwd=self.output_dir
                )
            
            logger.info(f"FFmpeg started (PID: {self.process.pid})")
            logger.info(f"FFmpeg log: {log_file}")
            return self.process
            
        except FileNotFoundError:
            logger.error("ffmpeg not found in PATH")
            raise FileNotFoundError("ffmpeg tidak terinstall")
        except Exception as e:
            logger.error(f"Error starting conversion: {e}")
            raise
    
    def stop_conversion(self, timeout: int = 10) -> None:
        """
        Stop ffmpeg process dengan graceful shutdown.
        
        Args:
            timeout: Waktu tunggu sebelum force kill dengan SIGKILL (detik)
        """
        if self.process and self.process.poll() is None:
            try:
                logger.info(f"Stopping ffmpeg (PID: {self.process.pid})")
                self.process.terminate()
                self.process.wait(timeout=timeout)
                logger.info("FFmpeg stopped gracefully")
            except subprocess.TimeoutExpired:
                logger.warning("Force killing ffmpeg after timeout")
                self.process.kill()
                self.process.wait()
            finally:
                self.process = None
    
    def is_running(self) -> bool:
        """Check apakah conversion masih berjalan."""
        if self.process:
            return self.process.poll() is None
        return False