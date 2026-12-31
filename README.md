# 📒 OpenKhata

[![Tests](https://github.com/ishaanchowdhury1/OpenKhata/actions/workflows/tests.yml/badge.svg)](https://github.com/ishaanchowdhury1/OpenKhata/actions/workflows/tests.yml)

A local-first digital khata (credit ledger) for a small kirana shop. It is a working prototype built for a real shop's use case, with voice entry that always asks the shopkeeper to confirm before saving.

Live demo: https://openkhata-demo.streamlit.app (demo mode, scripted extractor, data resets)

Everything runs on your own computer. There is no cloud service and no account.

## How it works

Voice → Whisper (local) → transcript → Gemma 3 4B via Ollama (local) → structured transaction → **shopkeeper confirms** → SQLite

AI only suggests. The ledger never saves an AI result without a human confirming it.

## Features

- Typed credit and payment entry
- Browser voice recording with local Whisper transcription
- Gemma 3 4B extracts customer, amount, items and credit/payment type
- Safety rules applied after the model (see below)
- Pick an existing customer when a spoken name is not recognised; creating a new customer needs explicit confirmation
- SQLite ledger with per-customer balance and history
- Optional WhatsApp reminder: opens a pre-filled message link. Nothing is sent automatically.

## Safety rules (tested)

- If two different money amounts are spoken, the amount is cleared and you must choose.
- Numbers that are quantities ("5 kg") are not treated as money.
- A future promise ("500 taka debe") is not recorded as a payment.
- Low model confidence forces confirmation.
- The database only accepts positive whole-rupee amounts and known transaction types.

## Known limitations

- Whisper `medium` can mishear Bengali, Hindi and English mixed speech and may write names in different scripts. That is why voice is an assisted flow, not an automatic one.
- Gemma 3 4B can still misread a sentence. The safety rules reduce that risk but do not remove it.
- Single user, single shop. No login, no backup, no multi-device sync.
- Tested on the rules, demo extractor and ledger code, not on a large set of real voice recordings.
- The demo mode uses a scripted extractor on typed or sample sentences; it is **not** the real voice flow (real voice needs local Whisper and Ollama with `gemma3:4b`).

## Requirements

- Python 3.11+
- FFmpeg
- [Ollama](https://ollama.com) with the `gemma3:4b` model
- Disk space and time for the Whisper `medium` model download

## Demo mode (no Ollama or Whisper)

Set `OPENKHATA_DEMO=1` (or run the app when Ollama is not reachable) to launch OpenKhata in demo mode:

```bash
OPENKHATA_DEMO=1 python -m streamlit run app/ui.py
```

Demo mode replaces Whisper and Gemma with a deterministic scripted extractor for typed or sample sentences (for example `"Rahul ne 500 ka saman liya"` or `"Sita paid 200"`). The app shows a banner reading **"Demo mode: scripted extractor, no AI model"**.

- It is **not** the real voice flow and does not run any AI model.
- The same post-extraction safety rules still run (two-amounts rule, quantity filtering, future-promise check, explicit confirmation before saving).
- Sample sentences use made-up customers only.

### Screenshots

![Demo mode confirmation screen](docs/demo-confirm-screen.png)

![Demo mode ledger showing updated balance](docs/demo-ledger-balance.png)

## Setup

```bash
git clone https://github.com/ishaanchowdhury1/OpenKhata.git
cd OpenKhata
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-voice.txt
ollama pull gemma3:4b
python -m streamlit run app/ui.py
```

For demo mode or typed entries only (without Whisper, PyTorch, or Ollama), install the light requirements instead:

```bash
pip install -r requirements.txt
OPENKHATA_DEMO=1 python -m streamlit run app/ui.py
```

## Data and privacy

Customer data is stored only in `data/openkhata.db` on your computer. The `data/` folder, database files and audio recordings are ignored by Git. Voice recordings are saved under `data/audio/`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

42 tests cover the extraction safety rules, demo mode (scripted extractor and banner logic), the SQLite ledger (using a temporary database, including duplicate-submit idempotency and database-level constraints) and the WhatsApp link. They do not need Ollama, Whisper, or PyTorch installed.

## License

MIT
