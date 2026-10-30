import json
from pathlib import Path
import numpy as np
from scipy.signal import find_peaks

PROFILE_PATH = Path.home() / ".openjarvis/voices/sir_voiceprint.json"

def extract_voice_features(audio_data, sr=16000):
    """Extract fundamental pitch frequency (F0) and spectral centroid."""
    if audio_data.ndim > 1:
        audio_data = audio_data.flatten()
        
    # Remove DC offset
    audio = audio_data - np.mean(audio_data)
    
    # Gate out silent chunks (RMS threshold)
    rms = np.sqrt(np.mean(audio**2))
    if rms < 0.005:
        return None  # Too quiet
        
    n = len(audio)
    # Fast Fourier Transform Autocorrelation for pitch estimation
    f = np.fft.rfft(audio, n=2*n)
    corr = np.fft.irfft(f * np.conj(f))[:n]
    
    # Human vocal cords range roughly 65 Hz to 350 Hz
    min_lag = int(sr / 350)
    max_lag = int(sr / 65)
    
    if max_lag >= len(corr):
        max_lag = len(corr) - 1
        
    peaks, _ = find_peaks(corr[min_lag:max_lag], distance=15)
    if len(peaks) > 0:
        best_peak = peaks[np.argmax(corr[min_lag + peaks])]
        lag = min_lag + best_peak
        f0 = float(sr / lag)
    else:
        f0 = 0.0
        
    # Spectral Centroid (Timbre / Vocal tract shape)
    spectrum = np.abs(np.fft.rfft(audio))
    freqs = np.fft.rfftfreq(len(audio), 1.0/sr)
    centroid = float(np.sum(freqs * spectrum) / (np.sum(spectrum) + 1e-9))
    
    return {
        "f0": f0,
        "centroid": centroid,
        "rms": float(rms)
    }

def enroll_sir_voice(audio_frames, sr=16000):
    """Enroll Sir's voice signature from audio frames."""
    f0_list = []
    centroid_list = []
    
    # Analyze in 0.5s windows
    window_size = int(sr * 0.5)
    for i in range(0, len(audio_frames) - window_size, window_size // 2):
        chunk = audio_frames[i:i+window_size]
        feats = extract_voice_features(chunk, sr)
        if feats and feats["f0"] > 65:
            f0_list.append(feats["f0"])
            centroid_list.append(feats["centroid"])
            
    if not f0_list:
        return False, "Could not detect clear speech in recording."
        
    profile = {
        "f0_mean": float(np.mean(f0_list)),
        "f0_std": float(np.std(f0_list)),
        "f0_min": float(np.min(f0_list)),
        "f0_max": float(np.max(f0_list)),
        "centroid_mean": float(np.mean(centroid_list)),
        "enrolled": True
    }
    
    PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROFILE_PATH.write_text(json.dumps(profile, indent=2))
    return True, f"Sir's voice enrolled successfully! Pitch: {profile['f0_mean']:.1f} Hz (±{profile['f0_std']:.1f} Hz)."

def is_sir_speaking(audio_frames, sr=16000):
    """Verify if speech matches Sir's enrolled voiceprint."""
    if not PROFILE_PATH.exists():
        # If no profile enrolled yet, allow pass by default
        return True, 1.0, "Default (No profile enrolled yet)"
        
    try:
        profile = json.loads(PROFILE_PATH.read_text())
        feats = extract_voice_features(audio_frames, sr)
        if not feats or feats["f0"] < 60:
            return False, 0.0, "Inaudible or silent"
            
        target_f0 = profile["f0_mean"]
        tolerance = max(profile["f0_std"] * 2.5, 45.0)  # Safe tolerance
        
        diff = abs(feats["f0"] - target_f0)
        if diff <= tolerance:
            confidence = max(0.0, 1.0 - (diff / tolerance))
            return True, confidence, f"Sir authenticated (Pitch: {feats['f0']:.1f}Hz, target: {target_f0:.1f}Hz)"
        else:
            return False, 0.0, f"Voice mismatch: {feats['f0']:.1f}Hz vs Sir's {target_f0:.1f}Hz"
    except Exception as e:
        return True, 0.5, f"Bypass on error: {e}"
