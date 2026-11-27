"""Generate natural read-aloud audio for abhiaks.de.

Usage (from the site folder):  python3 tools/make_audio.py
Needs: pip install piper-tts playwright  +  ffmpeg  +  the two Piper voice files in ./voices/
Re-run it whenever the website text changes.

How it works:
1. Opens index.html in a headless browser, switches to EN and then DE.
2. For every section marked data-speak, takes the visible text (the same text the
   Listen button would read), skipping buttons, icons and hidden helper text.
3. Rewrites a few things so they sound right when spoken (emails, abbreviations, symbols).
4. Piper turns the text into speech; ffmpeg compresses it to a small MP3:
   audio/en/<section-id>.mp3 and audio/de/<section-id>.mp3
"""
import pathlib, re, subprocess, sys, tempfile
from playwright.sync_api import sync_playwright

SITE = pathlib.Path(__file__).resolve().parent.parent
VOICES = {"en": "voices/en_US-lessac-high.onnx", "de": "voices/de_DE-thorsten-high.onnx"}

EXTRACT = """() => [...document.querySelectorAll('[data-speak]')].map(sec => {
  const c = sec.cloneNode(true);
  c.querySelectorAll('button,svg,.say,.sr,.cta,[aria-hidden=true]').forEach(n => n.remove());
  document.body.appendChild(c); c.style.position='absolute'; c.style.left='-99999px';
  const t = c.innerText; c.remove();
  return {id: sec.id, text: t};
})"""

def speakable(text, lang):
    t = text
    dot, at = (" Punkt ", " ät ") if lang == "de" else (" dot ", " at ")
    t = re.sub(r"([\w.+-]+)@([\w-]+)\.(\w+)", lambda m: f"{m.group(1).replace('.', dot)}{at}{m.group(2)}{dot}{m.group(3)}", t)
    t = re.sub(r"\b(?:https?://)?(www\.)?abhiaks\.de\b", f"abhiaks{dot}d e", t)
    t = t.replace("in/abhiaks-cse", "abhiaks c s e").replace("github.com/abhi-aks", "abhi-aks")
    t = t.replace("M.Sc. Computer Science", "Master's in Computer Science").replace("M.Sc.", "Master")
    t = t.replace("B.Tech Computer Science", "Bachelor of Technology in Computer Science").replace("B.Tech", "Bachelor of Technology")
    t = t.replace("(telc)", "").replace("CI/CD", "C I, C D").replace("ETL/ELT", "E T L and E L T" if lang == "en" else "E T L und E L T")
    t = re.sub(r"(\d{4})\s*[–-]\s*(\d{4})", r"\1 bis \2" if lang == "de" else r"\1 to \2", t)
    t = re.sub(r"([A-Za-z.]+ \d{4})\s*[–-]\s*", r"\1 bis " if lang == "de" else r"\1 to ", t)
    t = t.replace("~", "etwa " if lang == "de" else "about ").replace("→", "").replace("·", ",").replace("&", " und " if lang == "de" else " and ")
    t = t.replace("AZ-900", "A Z 900").replace("+49", "plus 49")
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    # make each line its own sentence so headings and list items get a short pause
    return "\n".join(l if l[-1] in ".!?:" else l + "." for l in lines)

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.goto((SITE / "index.html").as_uri())
        for lang, voice in VOICES.items():
            page.click(f"button[data-lang={lang}]")
            assert page.evaluate("document.documentElement.lang") == lang, "language switch failed"
            page.click("#filters button[data-f=all]")
            page.wait_for_timeout(200)
            out = SITE / "audio" / lang
            out.mkdir(parents=True, exist_ok=True)
            for sec in page.evaluate(EXTRACT):
                text = speakable(sec["text"], lang)
                with tempfile.TemporaryDirectory() as tmp:
                    wav = pathlib.Path(tmp) / "s.wav"
                    subprocess.run([sys.executable, "-m", "piper", "-m", str(SITE / voice), "-f", str(wav),
                                    "--sentence-silence", "0.35"], input=text.encode(), check=True,
                                   stderr=subprocess.DEVNULL)
                    mp3 = out / f"{sec['id']}.mp3"
                    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav), "-ac", "1", "-b:a", "56k", str(mp3)], check=True)
                print(f"{lang}/{sec['id']}.mp3  ({mp3.stat().st_size // 1024} KB)")
        browser.close()

if __name__ == "__main__":
    main()
