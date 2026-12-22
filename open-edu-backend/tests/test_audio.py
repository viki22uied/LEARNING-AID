import base64
import io
import wave

WS = "/api/v1/recommendations/stream"


def wav(seconds: float, rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(b"\0\0" * int(seconds * rate))
    return buffer.getvalue()


def analyze(client, name, data):
    return client.post("/api/v1/analyze", files={"audio": (name, data)})


def overlap(text, words):
    heard = set("".join(c for c in text.lower() if c.isalpha() or c in " '").split())
    return len(heard & words) / len(words)


def test_transcribes_real_speech(client, speech, speech_words):
    body = analyze(client, "misleading_name.flac", speech).json()
    assert overlap(body["transcript"]["text"], speech_words) > 0.8
    assert 0 < body["transcript"]["confidence"] <= 1
    assert body["concepts"]


def test_silence_gives_an_empty_result_not_the_file_name(client):
    body = analyze(client, "quantum_physics.wav", wav(1)).json()
    assert body["transcript"]["text"] == ""
    assert body["concepts"] == body["recommendations"] == []


def test_rejects_files_that_are_not_audio(client):
    assert analyze(client, "song.mp3", b"not audio at all").status_code == 422
    assert analyze(client, "empty.wav", b"").status_code == 422


def test_rejects_large_uploads(client):
    assert analyze(client, "big.wav", b"\0" * (1024 * 1024 + 1)).status_code == 413
    assert analyze(client, "bigger.wav", b"\0" * (3 * 1024 * 1024)).status_code == 413


def test_websocket_search_audio_and_bad_messages(client, speech, speech_words):
    with client.websocket_connect(WS) as socket:
        socket.send_json({"type": "search", "data": {"query": "photosynthesis"}})
        reply = socket.receive_json()
        assert reply["type"] == "recommendations"
        assert reply["data"]["results"][0]["title"] == "Photosynthesis"

        for text in ("{", "[]", '{"type": "nope"}', '{"type": "search", "data": null}'):
            socket.send_text(text)
            assert socket.receive_json()["type"] == "error"
        socket.send_json({"type": "audio_chunk", "data": {"audio_data": "!!", "is_final": True}})
        assert socket.receive_json()["type"] == "error"

        # A recording cut into pieces, as a browser sends it.
        half = len(speech) // 2
        for piece, final in ((speech[:half], False), (speech[half:], True)):
            data = {
                "audio_data": base64.b64encode(piece).decode(),
                "format": "flac",
                "is_final": final,
            }
            socket.send_json({"type": "audio_chunk", "data": data})
        while not (update := socket.receive_json())["data"]["transcript"]["is_final"]:
            assert update["type"] == "live_update"
        assert overlap(update["data"]["transcript"]["text"], speech_words) > 0.8
        assert update["data"]["concepts"]


def test_wav_chunks_are_joined_at_any_sample_rate(client):
    from app.api.websocket import AudioStream

    stream = AudioStream()
    stream.add(wav(1, 8000), "wav")
    stream.add(wav(1, 44100), "wav")
    assert abs(len(stream.samples) - 32000) < 100
