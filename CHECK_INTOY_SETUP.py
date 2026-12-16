import sys, urllib.request, json, platform
import kat_ollama
MODEL=kat_ollama.recommended_model()
print("KAT — Intoy Setup Check")
print("Python:",sys.version.split()[0])
print("OS:",platform.platform())
try:
    with urllib.request.urlopen("http://127.0.0.1:11434/api/tags",timeout=3) as r:
        data=json.loads(r.read().decode())
    models=[m.get("name","?") for m in data.get("models",[])]
    print("Ollama: OK")
    print("Models:",", ".join(models) or "(none)")
    print(MODEL+":","READY" if MODEL in models else "NOT FOUND - press Set Up Intoy AI in Kat (Settings > AI & Model)")
except Exception as e:
    print("Ollama: NOT REACHABLE",e)
for name in ["sounddevice","speech_recognition","numpy","ddgs","PySide6"]:
    try: __import__(name); print(name+": OK")
    except Exception as e: print(name+": MISSING",e)
try:
    import sounddevice as sd
    inputs=[(i,d.get('name','?')) for i,d in enumerate(sd.query_devices()) if d.get('max_input_channels',0)>0]
    print("Input-capable microphone devices:",len(inputs))
    for i,n in inputs[:12]: print(" ",i,n)
except Exception as e:
    print("Audio device check failed:",e)
input("Press Enter to close...")
