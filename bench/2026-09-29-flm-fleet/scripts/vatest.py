#!/usr/bin/env python3
"""Verify vision and audio actually work before declaring them to clients.

Usage: vatest.py <model> <port> <image> <wav>

Declaring a modality a client will then send and the endpoint rejects turns a
graceful "unsupported" into an error on every attachment, so prove it first.
Probes several request shapes because FLM's multimodal surface is undocumented.
"""
import base64, json, mimetypes, os, sys, urllib.request

M, P, IMG, WAV = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
BASE = f"http://127.0.0.1:{P}"

def post_json(path, body, timeout=600):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def b64(path):
    return base64.b64encode(open(path, "rb").read()).decode()

def content(d):
    return (d["choices"][0]["message"].get("content") or "").strip()

print("=== endpoints advertised")
for ep in ("/v1/models", "/v1/embeddings", "/v1/audio/transcriptions"):
    try:
        urllib.request.urlopen(BASE + ep, timeout=10)
        print(f"  {ep:28} 200")
    except urllib.error.HTTPError as e:
        print(f"  {ep:28} HTTP {e.code} (exists, wrong method/body)")
    except Exception as e:
        print(f"  {ep:28} {str(e)[:50]}")

print("\n=== VISION")
mime = mimetypes.guess_type(IMG)[0] or "image/png"
shapes = {
  "image_url data-uri": [{"type": "text", "text": "Describe this image in one sentence."},
                         {"type": "image_url",
                          "image_url": {"url": f"data:{mime};base64,{b64(IMG)}"}}],
  "image b64_json":     [{"type": "text", "text": "Describe this image in one sentence."},
                         {"type": "image", "image": b64(IMG)}],
}
vision_ok = False
for name, parts in shapes.items():
    try:
        d = post_json("/v1/chat/completions", {"model": M, "stream": False, "max_tokens": 120,
            "temperature": 0.3, "messages": [{"role": "user", "content": parts}]})
        t = content(d)
        print(f"  {name:20} OK  {t[:100]}")
        vision_ok = True
        break
    except urllib.error.HTTPError as e:
        print(f"  {name:20} HTTP {e.code} {e.read()[:90].decode('utf-8','replace')}")
    except Exception as e:
        print(f"  {name:20} {str(e)[:90]}")

print("\n=== AUDIO")
audio_ok = False
# a) whisper-style multipart transcription
try:
    boundary = "----flmprobe"
    data = open(WAV, "rb").read()
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"model\"\r\n\r\nwhisper-v3:turbo\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"a.wav\"\r\n"
            f"Content-Type: audio/wav\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(BASE + "/v1/audio/transcriptions", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=600) as r:
        o = json.loads(r.read())
    print(f"  transcriptions       OK  {json.dumps(o)[:160]}")
    audio_ok = True
except urllib.error.HTTPError as e:
    print(f"  transcriptions       HTTP {e.code} {e.read()[:90].decode('utf-8','replace')}")
except Exception as e:
    print(f"  transcriptions       {str(e)[:90]}")

# b) native audio understanding in chat
for name, parts in {
  "input_audio":  [{"type": "text", "text": "Transcribe the speech in this audio."},
                   {"type": "input_audio", "input_audio": {"data": b64(WAV), "format": "wav"}}],
  "audio_url":    [{"type": "text", "text": "Transcribe the speech in this audio."},
                   {"type": "audio_url", "audio_url": {"url": f"data:audio/wav;base64,{b64(WAV)}"}}],
}.items():
    try:
        d = post_json("/v1/chat/completions", {"model": M, "stream": False, "max_tokens": 160,
            "temperature": 0.3, "messages": [{"role": "user", "content": parts}]})
        print(f"  chat {name:16} OK  {content(d)[:110]}")
        audio_ok = True
        break
    except urllib.error.HTTPError as e:
        print(f"  chat {name:16} HTTP {e.code} {e.read()[:80].decode('utf-8','replace')}")
    except Exception as e:
        print(f"  chat {name:16} {str(e)[:80]}")

print("\n" + json.dumps({"model": M, "vision": vision_ok, "audio": audio_ok}))
