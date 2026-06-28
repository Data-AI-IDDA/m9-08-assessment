import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "True"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

from collections import deque
import asyncio
import queue
import re
import sys
import threading
from pathlib import Path

import numpy as np
import edge_tts
import ollama
import pygame
import sounddevice as sd
from faster_whisper import WhisperModel
from gtts import gTTS
from gtts.lang import tts_langs


BASE_DIR = Path(__file__).resolve().parent
RESPONSE_AUDIO = BASE_DIR / "response.mp3"

SAMPLE_RATE = int(os.getenv("SAMPLE_RATE", "16000"))
CHANNELS = 1
FRAME_MS = int(os.getenv("FRAME_MS", "100"))
FRAME_SAMPLES = int(SAMPLE_RATE * FRAME_MS / 1000)

# Tuning knobs. If the microphone is weak, lower START_RMS to 0.008.
START_RMS = float(os.getenv("START_RMS", "0.005"))
END_RMS = float(os.getenv("END_RMS", "0.003"))
MIN_UTTERANCE_MS = int(os.getenv("MIN_UTTERANCE_MS", "700"))
SILENCE_AFTER_MS = int(os.getenv("SILENCE_AFTER_MS", "900"))
MAX_UTTERANCE_MS = int(os.getenv("MAX_UTTERANCE_MS", "12000"))
PRE_ROLL_MS = int(os.getenv("PRE_ROLL_MS", "300"))

# For Azerbaijani speech, medium is much better than small. Use small if CPU is too slow:
# WHISPER_MODEL=small python3 app.py
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "medium")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
CPU_THREADS = int(os.getenv("CPU_THREADS", str(max(1, (os.cpu_count() or 4) - 1))))

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
INPUT_DEVICE = os.getenv("INPUT_DEVICE") or None
TTS_FALLBACK_LANG = os.getenv("TTS_FALLBACK_LANG", "tr")
TTS_LANG = "az" if "az" in tts_langs() else TTS_FALLBACK_LANG
EDGE_TTS_VOICE = os.getenv("EDGE_TTS_VOICE", "az-AZ-BanuNeural")
USE_EDGE_TTS = os.getenv("USE_EDGE_TTS", "1") != "0"

audio_queue = queue.Queue()
is_speaking = threading.Event()


def audio_callback(indata, frames, time_info, status):
    if status:
        print(status, file=sys.stderr)
    if is_speaking.is_set():
        return
    mono = indata[:, 0] if indata.ndim > 1 else indata
    audio_queue.put(mono.astype(np.float32, copy=True))


def rms(chunk):
    if chunk.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(chunk, dtype=np.float32))))


def prepare_audio(audio_data):
    audio_data = audio_data.astype(np.float32, copy=False)
    audio_data = audio_data - float(np.mean(audio_data))
    peak = float(np.max(np.abs(audio_data))) if audio_data.size else 0.0
    if peak > 0.001:
        audio_data = np.clip(audio_data / peak * 0.95, -1.0, 1.0)
    return audio_data


def clean_transcript(text):
    text = re.sub(r"\[[^\]]+\]|\([^\)]+\)", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .,-")
    return text


def looks_like_noise(text):
    lowered = text.casefold()
    reject_phrases = (
        "altyazı",
        "abone ol",
        "subscribe",
        "like edin",
        "izlədiyiniz üçün",
        "təşəkkürlər izlədiyiniz",
        "www.",
    )
    return any(phrase in lowered for phrase in reject_phrases)


def transcribe_audio(stt_model, audio_data):
    segments, info = stt_model.transcribe(
        audio_data,
        language="az",
        task="transcribe",
        beam_size=5,
        best_of=5,
        vad_filter=True,
        vad_parameters={
            "min_silence_duration_ms": 500,
            "speech_pad_ms": 300,
        },
        initial_prompt=(
            "Bu telekommunikasiya müştəri xidmətləri zəngidir. "
            "Danışıq Azərbaycan dilindədir. Mövzular: balans, borc, internet, "
            "tarif, SIM kart, nömrə, ödəniş, operator, texniki problem."
        ),
        temperature=[0.0, 0.2],
        condition_on_previous_text=False,
        compression_ratio_threshold=2.4,
        log_prob_threshold=-1.0,
        no_speech_threshold=0.65,
    )

    accepted = []
    for segment in segments:
        segment_text = clean_transcript(segment.text)
        if not segment_text:
            continue
        if segment.no_speech_prob > 0.75:
            continue
        if getattr(segment, "avg_logprob", 0.0) < -1.25:
            continue
        accepted.append(segment_text)

    transcript = clean_transcript(" ".join(accepted))
    if looks_like_noise(transcript):
        return ""

    if transcript:
        print(
            f"📝 STT: dil={info.language}, ehtimal={info.language_probability:.2f}, "
            f"müddət={info.duration:.1f}s"
        )
    return transcript


def ollama_content(response):
    try:
        return response["message"]["content"]
    except (KeyError, TypeError):
        return response.message.content


def clean_llm_response(text):
    text = re.sub(r"(?i)^(müştəri|köməkçi|operator|assistant|system)\s*:\s*", "", text.strip())
    replacements = {
        "app-dan": "tətbiqdən",
        "appdan": "tətbiqdən",
        "app": "tətbiq",
        "yahut": "yaxud",
        "veb site": "veb-sayt",
        "müşteri": "müştəri",
        "uygulama": "tətbiq",
        "bakiye": "balans",
    }
    for bad, good in replacements.items():
        text = re.sub(re.escape(bad), good, text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" \n\"'")


def rule_based_response(text):
    lowered = text.casefold()

    intent_rules = [
        (
            ("balans", "qalıq", "hesabımda", "pul", "borc"),
            "Balansınızı yoxlamaq üçün mobil tətbiqdə Balans bölməsinə daxil olun; istəsəniz, nömrənizi deyin, mən də yoxlamağa kömək edim.",
        ),
        (
            ("internet", "şəbəkə", "çekmir", "işləmir", "sürət", "bağlantı"),
            "Zəhmət olmasa telefonu yenidən başladın və mobil internetin aktiv olduğunu yoxlayın; problem qalarsa, nömrəniz üzrə texniki yoxlama aça bilərəm.",
        ),
        (
            ("tarif", "paket", "kampaniya", "dəyişmək", "meqabayt", "gb"),
            "Sizə uyğun tarifi seçmək üçün aylıq danışıq və internet ehtiyacınızı deyin, mən ən uyğun paketi təklif edim.",
        ),
        (
            ("ödəniş", "kart", "ödədim", "balansa oturmadı", "çek"),
            "Ödənişiniz balansa düşməyibsə, məbləği və ödəniş vaxtını deyin, əməliyyatı yoxlamağa kömək edim.",
        ),
        (
            ("sim", "sim kart", "pin", "puk", "nömrəmi", "itirmişəm"),
            "SIM kartla bağlı əməliyyat üçün şəxsiyyət təsdiqi lazımdır; nömrənizi deyin, uyğun proseduru izah edim.",
        ),
        (
            ("operator", "insan", "canlı", "əməkdaş", "danışmaq istəyirəm"),
            "Sizi canlı operatora yönləndirə bilərəm; zəhmət olmasa müraciətinizin mövzusunu bir cümlə ilə qeyd edin.",
        ),
    ]

    for keywords, answer in intent_rules:
        if any(keyword in lowered for keyword in keywords):
            return answer
    return ""


def response_needs_retry(text):
    if not text:
        return True
    if re.search(r"[а-яА-ЯёЁ]", text):
        return True
    lowered = text.casefold()
    wrong_markers = (
        "i can",
        "please",
        "customer",
        "sorry",
        "how can i",
        "account balance",
        "yahut",
        "veb site",
        "app-dan",
        "uygulama",
        "müşteri",
    )
    return any(marker in lowered for marker in wrong_markers)


async def save_edge_tts(text):
    communicate = edge_tts.Communicate(text=text, voice=EDGE_TTS_VOICE)
    await communicate.save(str(RESPONSE_AUDIO))


def ask_ollama(messages, *, temperature=0.15, num_predict=120):
    response = ollama.chat(
        model=OLLAMA_MODEL,
        messages=messages,
        stream=False,
        options={
            "temperature": temperature,
            "top_p": 0.8,
            "repeat_penalty": 1.12,
            "num_predict": num_predict,
        },
    )
    return clean_llm_response(ollama_content(response))


def generate_llm_assist(text):
    print("\n💡 [AI cavabı]: ", end="", flush=True)

    fixed_answer = rule_based_response(text)
    if fixed_answer:
        print(fixed_answer)
        print("=" * 50)
        speak_text(fixed_answer)
        return

    system_instruction = (
        "Sən Azərbaycan dilində danışan telekommunikasiya kontakt mərkəzi operatorusan. "
        "Yalnız Azərbaycan türkcəsində, latın əlifbası ilə cavab ver. "
        "Rusca, ingiliscə və Türkiyə türkcəsi üslubundan istifadə etmə. "
        "Bu sözləri seç: tətbiq, veb-sayt, yaxud, daxil olun, nömrə, balans. "
        "Bu sözlərdən qaç: app, yahut, müşteri, uygulama, bakiye. "
        "Cavab maksimum iki qısa cümlə olsun. Müştəriyə konkret növbəti addımı de."
    )
    user_prompt = (
        f"Müştərinin dediyi: {text}\n"
        "Bu müştəriyə peşəkar, təbii və qısa Azərbaycan dilində cavab yaz."
    )

    try:
        answer = ask_ollama(
            [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": user_prompt},
            ]
        )

        if response_needs_retry(answer):
            answer = ask_ollama(
                [
                    {"role": "system", "content": system_instruction},
                    {
                        "role": "user",
                        "content": (
                            "Aşağıdakı cavabı təmiz Azərbaycan dilinə çevir. "
                            "Yalnız son cavabı yaz, izah vermə:\n"
                            f"{answer or text}"
                        ),
                    },
                ],
                temperature=0.05,
                num_predict=100,
            )

        print(answer)
        print("=" * 50)
        if answer:
            speak_text(answer)
    except Exception as exc:
        print(f"\n❌ Ollama xətası: {exc}")
        print("Ollama işləyirsə yoxlayın: ollama serve")


def speak_text(text):
    try:
        is_speaking.set()
        print(f"\n🌍 TTS hazırlanır: {text}")

        if pygame.mixer.music.get_busy():
            pygame.mixer.music.stop()
        if hasattr(pygame.mixer.music, "unload"):
            pygame.mixer.music.unload()

        if USE_EDGE_TTS:
            try:
                print(f"🔊 Azərbaycan TTS səsi: {EDGE_TTS_VOICE}")
                asyncio.run(save_edge_tts(text))
            except Exception as exc:
                print(f"⚠️ Edge Azərbaycan TTS alınmadı ({exc}); fallback istifadə olunur.")
                save_gtts(text)
        else:
            save_gtts(text)

        pygame.mixer.music.load(str(RESPONSE_AUDIO))
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.Clock().tick(20)
        print("✓ Səsləndirmə bitdi.")
    except Exception as exc:
        print(f"❌ Səsləndirmə xətası: {exc}")
    finally:
        with audio_queue.mutex:
            audio_queue.queue.clear()
        is_speaking.clear()


def save_gtts(text):
    try:
        if TTS_LANG != "az":
            print(f"ℹ️ gTTS 'az' dəstəyi tapılmadı; TTS dili '{TTS_LANG}' seçildi.")
        tts = gTTS(text=text, lang=TTS_LANG, slow=False)
        tts.save(str(RESPONSE_AUDIO))
    except Exception as exc:
        fallback_lang = "tr" if TTS_LANG != "tr" else "en"
        print(f"⚠️ gTTS alınmadı ({exc}); '{fallback_lang}' fallback istifadə olunur.")
        tts = gTTS(text=text, lang=fallback_lang, slow=False)
        tts.save(str(RESPONSE_AUDIO))


def print_startup():
    print("Sistem başladılır...")
    print(f"STT modeli: {WHISPER_MODEL} ({WHISPER_DEVICE}, {WHISPER_COMPUTE_TYPE})")
    print(f"LLM modeli: {OLLAMA_MODEL}")
    print(f"TTS: Edge={USE_EDGE_TTS}, səs={EDGE_TTS_VOICE}, fallback={TTS_LANG}")
    print(f"Mikrofon həddi: start={START_RMS}, end={END_RMS}")
    if INPUT_DEVICE:
        print(f"Giriş cihazı: {INPUT_DEVICE}")


def listen_loop(stt_model):
    pre_roll_frames = max(1, PRE_ROLL_MS // FRAME_MS)
    silence_frames_needed = max(1, SILENCE_AFTER_MS // FRAME_MS)
    min_samples = int(SAMPLE_RATE * MIN_UTTERANCE_MS / 1000)
    max_samples = int(SAMPLE_RATE * MAX_UTTERANCE_MS / 1000)

    pre_roll = deque(maxlen=pre_roll_frames)
    recording = []
    recorded_samples = 0
    silent_frames = 0
    is_recording = False

    print("\n🎙️ Canlı dinləmə başladı. Danışın, susanda sistem cavab verəcək. (Ctrl+C)")
    print(f"   Aktivasiya hədd: START_RMS={START_RMS:.4f}  (mic səviyyəsi hər 3s göstəriləcək)")

    debug_frames = 0
    debug_peak = 0.0
    debug_interval = max(1, 3000 // FRAME_MS)  # ~3 saniyəlik frame sayı

    while True:
        chunk = audio_queue.get()
        level = rms(chunk)

        # Periodic mic level debug
        debug_frames += 1
        if level > debug_peak:
            debug_peak = level
        if debug_frames >= debug_interval:
            status = "🔴 SUSUR" if debug_peak < START_RMS else "🟢 SƏS VAR"
            print(f"\r📊 Mic səviyyəsi: {debug_peak:.5f}  (hədd={START_RMS:.4f}) {status}   ", end="", flush=True)
            debug_frames = 0
            debug_peak = 0.0

        if not is_recording:
            pre_roll.append(chunk)
            if level >= START_RMS:
                is_recording = True
                recording = list(pre_roll)
                recorded_samples = sum(len(item) for item in recording)
                silent_frames = 0
                print("\n🎧 Danışıq tutuldu...")
            continue

        recording.append(chunk)
        recorded_samples += len(chunk)

        if level < END_RMS:
            silent_frames += 1
        else:
            silent_frames = 0

        enough_audio = recorded_samples >= min_samples
        silence_finished = silent_frames >= silence_frames_needed
        too_long = recorded_samples >= max_samples

        if enough_audio and (silence_finished or too_long):
            audio_data = prepare_audio(np.concatenate(recording))
            transcript = transcribe_audio(stt_model, audio_data)

            pre_roll.clear()
            recording = []
            recorded_samples = 0
            silent_frames = 0
            is_recording = False

            if transcript and len(transcript.split()) > 1:
                print(f"\n🗣️ [Müştəri]: {transcript}")
                generate_llm_assist(transcript)
            elif transcript:
                print(f"⚠️ Çox qısa fraza ötürüldü: {transcript}")
            else:
                print("⚠️ Aydın nitq tutulmadı, yenidən danışın.")


def main():
    print_startup()
    pygame.mixer.init()
    stt_model = WhisperModel(
        WHISPER_MODEL,
        device=WHISPER_DEVICE,
        compute_type=WHISPER_COMPUTE_TYPE,
        cpu_threads=CPU_THREADS,
    )
    print("✓ Whisper modeli hazırdır.")

    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=CHANNELS,
        dtype="float32",
        blocksize=FRAME_SAMPLES,
        device=INPUT_DEVICE,
        callback=audio_callback,
    ):
        listen_loop(stt_model)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nSistem dayandırıldı.")
