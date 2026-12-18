import io
import wave
import urllib.parse
import requests
import numpy as np
from scipy.io import wavfile

SAMPLE_RATE = 22050

# SAME AFSK Constants
MARK_FREQ = 2083.3333  # Binary 1
SPACE_FREQ = 1562.5    # Binary 0
BIT_DURATION = 1.0 / 520.8333  # ~1.92 ms per bit

def _generate_tone(freqs, duration, amplitude=0.5):
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    signal = np.zeros_like(t)
    for f in freqs:
        signal += np.sin(2 * np.pi * f * t)
    signal = (signal / len(freqs)) * amplitude
    return signal

def _encode_same_burst(same_string):
    # 16-byte preamble (0xAB repeated 16 times) + ASCII SAME string
    preamble = b'\xab' * 16
    payload = preamble + same_string.encode('ascii')
    
    samples = []
    samples_per_bit = int(round(SAMPLE_RATE * BIT_DURATION))
    t_bit = np.arange(samples_per_bit) / SAMPLE_RATE
    
    mark_wave = 0.6 * np.sin(2 * np.pi * MARK_FREQ * t_bit)
    space_wave = 0.6 * np.sin(2 * np.pi * SPACE_FREQ * t_bit)

    for byte in payload:
        # LSB first for EAS SAME
        for bit_idx in range(8):
            bit = (byte >> bit_idx) & 1
            samples.append(mark_wave if bit == 1 else space_wave)
            
    return np.concatenate(samples)

def generate_same_header_and_eom(same_header_str):
    # 3 bursts separated by 1 second of silence
    silence_1s = np.zeros(SAMPLE_RATE)
    burst = _encode_same_burst(same_header_str)
    header_audio = np.concatenate([
        burst, silence_1s, burst, silence_1s, burst, silence_1s
    ])
    
    eom_burst = _encode_same_burst("NNNN")
    eom_audio = np.concatenate([
        silence_1s, eom_burst, silence_1s, eom_burst, silence_1s, eom_burst
    ])
    return header_audio, eom_audio

def generate_ebs_attention_tone(duration=8.0):
    # Classic EBS Two-Tone Attention Signal: 853 Hz + 960 Hz
    return _generate_tone([853.0, 960.0], duration, amplitude=0.6)

def fetch_dectalk_paul_wav(text):
    """Fetches authentic DECtalk 'Perfect Paul' TTS audio."""
    # Clean text for DECtalk compatibility
    clean_text = text.replace("\n", " ").replace("*", "").strip()[:1800]
    encoded = urllib.parse.quote(clean_text)
    url = f"https://cyzon.us{encoded}"
    try:
        resp = requests.get(url, timeout=15)
        if resp.status_code == 200 and len(resp.content) > 100:
            rate, data = wavfile.read(io.BytesIO(resp.content))
            # Convert to mono float32 normalized
            if data.ndim > 1:
                data = data[:, 0]
            data = data.astype(np.float32) / 32768.0
            # Resample to SAMPLE_RATE if needed
            if rate != SAMPLE_RATE:
                num_samples = int(len(data) * SAMPLE_RATE / rate)
                data = np.interp(
                    np.linspace(0, len(data), num_samples, endpoint=False),
                    np.arange(len(data)),
                    data
                )
            return data
    except Exception as e:
        print(f"[TTS Warning] DECtalk endpoint unreachable ({e}), inserting silence placeholder.")
    return np.zeros(SAMPLE_RATE * 2, dtype=np.float32)

def build_full_eas_broadcast(same_header_str, broadcast_text, output_path):
    header_audio, eom_audio = generate_same_header_and_eom(same_header_str)
    ebs_tone = generate_ebs_attention_tone(duration=8.0)
    silence_half = np.zeros(int(SAMPLE_RATE * 0.5))
    voice_audio = fetch_dectalk_paul_wav(broadcast_text)

    full_mix = np.concatenate([
        header_audio,
        ebs_tone,
        silence_half,
        voice_audio,
        eom_audio
    ])

    # Normalize and export to 16-bit PCM WAV
    full_mix = np.clip(full_mix, -1.0, 1.0)
    pcm_data = (full_mix * 32767).astype(np.int16)
    wavfile.write(output_path, SAMPLE_RATE, pcm_data)
    return output_path
