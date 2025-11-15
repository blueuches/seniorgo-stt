import os
import wave
import json
import tempfile
import subprocess

from flask import Flask, request, jsonify
from vosk import Model, KaldiRecognizer

app = Flask(__name__)

# ---------- Load Vosk model once at startup ----------
MODEL_PATH = os.environ.get("VOSK_MODEL_PATH", "model")

if not os.path.exists(MODEL_PATH):
    raise RuntimeError(f"Model path {MODEL_PATH} does not exist")

print(f"Loading Vosk model from {MODEL_PATH}...")
model = Model(MODEL_PATH)
print("Vosk model loaded.")

# ---------- Helper: convert any audio to 16k mono WAV using ffmpeg ----------
def convert_to_wav16k(input_bytes: bytes, in_format: str = "webm") -> str:
    """
    Saves input bytes to a temp file, runs ffmpeg to convert to 16k mono WAV,
    returns path to converted wav file.
    """
    tmp_dir = tempfile.mkdtemp()
    input_path = os.path.join(tmp_dir, f"input.{in_format}")
    output_path = os.path.join(tmp_dir, "output.wav")

    # write original bytes
    with open(input_path, "wb") as f:
        f.write(input_bytes)

    # ffmpeg: convert to 16k mono PCM
    cmd = [
        "ffmpeg",
        "-y",
        "-i", input_path,
        "-ar", "16000",    # sample rate
        "-ac", "1",        # mono
        "-f", "wav",
        output_path
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return output_path


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/stt", methods=["POST"])
def stt():
    """
    Expects:
      - Content-Type: audio/webm  (or multipart/form-data 'audio')
      - Body: audio blob recorded from MediaRecorder
    Returns:
      { "text": "..." }
    """

    # 1) Get bytes
    audio_bytes = None
    in_format = "webm"

    if request.content_type and "multipart/form-data" in request.content_type:
        # front-end sent: formData.append('audio', blob, 'audio.webm')
        file = request.files.get("audio")
        if not file:
            return jsonify({"error": "No audio file in form-data"}), 400
        audio_bytes = file.read()
        # try to guess format from filename
        if file.filename.endswith(".ogg"):
            in_format = "ogg"
    else:
        # raw body
        audio_bytes = request.get_data()

    if not audio_bytes:
        return jsonify({"error": "No audio data received"}), 400

    # 2) Convert to 16k mono WAV
    try:
        wav_path = convert_to_wav16k(audio_bytes, in_format=in_format)
    except Exception as e:
        return jsonify({"error": f"ffmpeg conversion failed: {str(e)}"}), 500

    # 3) Run Vosk
    try:
        wf = wave.open(wav_path, "rb")

        if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or wf.getframerate() != 16000:
            return jsonify({"error": "Converted WAV is not 16k mono PCM"}), 500

        rec = KaldiRecognizer(model, wf.getframerate())
        rec.SetWords(True)

        while True:
            data = wf.readframes(4000)
            if len(data) == 0:
                break
            if rec.AcceptWaveform(data):
                pass

        result = rec.FinalResult()
        result_json = json.loads(result)
        text = result_json.get("text", "")

        return jsonify({"text": text}), 200

    except Exception as e:
        return jsonify({"error": f"Recognition failed: {str(e)}"}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port)
