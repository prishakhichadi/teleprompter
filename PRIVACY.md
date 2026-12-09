# Privacy policy

_Last updated: 2026-12-10. Draft prepared for review by the project owner._

Throughline is designed so that your presentation stays yours.

## What stays on your computer

- **Microphone audio** is processed in memory to produce text and is never
  written to disk or sent anywhere.
- **Transcripts, imported decks and scripts, reports and session history**
  are stored only in your user data folder. Turn off "Keep a history of my
  sessions" in Settings to stop saving history; delete the folder to remove it.
- **API keys** you enter are stored in your operating system's keychain.

## What can leave your computer, and only when

| Feature | Default | What is sent | To whom |
|---|---|---|---|
| Model download | First run | Standard HTTPS requests for model files | Hugging Face |
| Update check | On | A request for the latest release number | GitHub |
| Cloud recovery summaries | Off | The text of the points you skipped (never audio) | The provider you chose (OpenAI or Anthropic) under your own API key and their terms |
| Usage statistics | Off | Event names and numbers only (e.g. session length, slide count, app version). Never text, audio or file names | Not sent anywhere in this version: queued locally for you to inspect |
| Crash reports | Off | Nothing automatically. If enabled, after a crash you can review a report (your home folder name removed) and choose to open a pre-filled GitHub issue | GitHub, only if you submit it |

Ollama runs on your own computer; choosing it keeps summaries local.

## Children

Throughline is a general-purpose tool and does not knowingly collect data from anyone.

## Contact

Questions: open an issue at https://github.com/prishakhichadi/teleprompter/issues.
