<a id="readme-top"></a>

<div align="center">

<img src="docs/images/logo.svg" alt="Setu logo, a bridge" width="96">

# Setu

**A family voice call where everyone speaks their own language, translated while they are still talking**

**[Try it live](https://129-154-33-115.sslip.io/setu)** &middot; [Quick start](#getting-started) &middot; [How it works](#how-it-works) &middot; [Results](#testing-and-evaluation)

</div>

<details>
  <summary><strong>Table of contents</strong></summary>
  <ol>
    <li><a href="#about-the-project">About the project</a></li>
    <li>
      <a href="#getting-started">Getting started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
        <li><a href="#configuration">Configuration</a></li>
        <li><a href="#phones-and-other-laptops">Phones and other laptops</a></li>
        <li><a href="#deploy-on-a-server">Deploy on a server</a></li>
      </ul>
    </li>
    <li><a href="#features">Features</a></li>
    <li><a href="#usage">Usage</a></li>
    <li><a href="#how-it-works">How it works</a></li>
    <li><a href="#sarvam-apis-used">Sarvam APIs used</a></li>
    <li><a href="#project-structure">Project structure</a></li>
    <li><a href="#testing-and-evaluation">Testing and evaluation</a></li>
    <li><a href="#troubleshooting">Troubleshooting</a></li>
    <li><a href="#references">References</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
  </ol>
</details>

---

## About the project

<img src="docs/images/landing.png" alt="The Setu landing page: Call your family in your language. They hear you in theirs." width="100%">

Dida speaks Bengali. Her grandson in Pune speaks English. They call less because they can't really
talk. With Setu they share one call: she hears and reads him in Bengali, he hears and reads her in
English. Setu works in 11 Indian languages: Hindi, Bengali, English, Tamil, Telugu, Marathi,
Gujarati, Kannada, Malayalam, Punjabi and Odia. Built on Sarvam AI for the Sarvam Year-End
Hackathon, *Call Family More* track.

> **The core idea.** Setu does not wait for you to finish. A small model we trained predicts where a
> sentence can safely be cut, and that piece is translated and spoken while Setu keeps listening for
> the rest. In English the translated voice often starts before the speaker has stopped.

**Live:** https://129-154-33-115.sslip.io/setu (real Sarvam calls, capped at 25 credits in total).
Open it in two browsers or on two phones, start a call in one and join with the code in the other.

**Demo video (27 s, with sound):** [docs/setu-demo.mp4](docs/setu-demo.mp4). A real recorded call:
Dadu plays two Hindi test clips, Arjun hears and reads them in Bengali. The doctor's "5, no no, 6
o'clock" comes out as just 6, and "ढाई लाख" stays two and a half lakh.

### Highlights

| Highlight | What it means |
|---|---|
| **Translated while you talk** | A GRU cut model starts translating mid-sentence; listening, translating and speaking overlap |
| **Right for Hindi and Bengali** | The verb comes last, so pieces are only cut after a verb; measured quality 88.8 chrF against whole sentences |
| **Numbers the way elders say them** | ₹2,00,000 not ₹200,000, 7:15 spoken as *सवा सात बजे* / *সোয়া সাতটায়*, and "no wait, Tuesday" keeps Tuesday |
| **11 Indian languages** | Any pair of Hindi, Bengali, English, Tamil, Telugu, Marathi, Gujarati, Kannada, Malayalam, Punjabi and Odia |
| **Their language, end to end** | The join and call screens switch to Hindi or Bengali; the translated voice matches the speaker's gender |
| **No GPU** | The cut model is numpy on the CPU (about 1 ms per decision); everything else is a Sarvam API call |
| **Calling more** | A calendar of who to call and when, who is due a call, and a short summary after each call |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Getting started

### Prerequisites

| Requirement | Notes |
|---|---|
| **[uv](https://docs.astral.sh/uv/getting-started/installation/)** | Installs Python 3.12 and the backend's packages |
| **[Node.js](https://nodejs.org) 20 or later** | For the web app |
| **A Sarvam API key** | Only for real speech. Demo mode needs no key |
| **Chrome, Edge or Firefox** with a microphone | Two windows (one private) are enough to try a call alone |

### Installation

1. Clone the repository.
   ```sh
   git clone https://github.com/Bikram-ghuku/sarvam-hackathon.git
   cd sarvam-hackathon
   ```
2. Start Setu. The first run installs everything.
   ```sh
   ./run.sh            # demo mode: free, no key, captions are canned sample sentences
   ```
3. For real speech, put your key in `.env` and start in real mode.
   ```sh
   echo "SARVAM_API_KEY=your-key" > .env
   ./run.sh --real
   ```
4. Open [http://localhost:3000](http://localhost:3000), start a call, and open the invite link in a
   second window. Talk, or press **Test clip** to play a recorded Hindi, Bengali or English sentence
   into the call.

| Command | Effect |
|---|---|
| `./run.sh` | Demo mode: the whole product runs with zero credits |
| `./run.sh --real` | Real Sarvam speech, translation and voice |
| `SETU_API_PORT=8100 SETU_WEB_PORT=3100 ./run.sh` | Use other ports |
| `curl localhost:8000/health` | Shows `"cut_model": true` when the GRU is loaded, and the credits spent |
| `Ctrl+C` | Stops everything `run.sh` started |

### Configuration

Settings are environment variables, read from `.env` or the shell.

| Area | Setting | Default |
|---|---|---|
| Sarvam | `SARVAM_API_KEY` | empty (needed for `--real`) |
| Demo mode | `SETU_MOCK` | `1` under `./run.sh`, `0` under `--real` |
| Credit caps | `SETU_BUDGET` (per process), `SETU_ROOM_BUDGET` (per call) | 25, 15 |
| Cut model | `SETU_LAAL`, `SETU_LAAL_TH` | on, 0.6 |
| Cut rules | `SETU_VETO` (no-end words), `SETU_VERB_END` (Hindi/Bengali pieces end on a verb) | on, on |
| Revision | `SETU_REVISE` (retranslate the whole sentence and correct early pieces) | on |
| Voice speed | `SETU_TTS_PACE` | 1.15 |
| Capacity | `SETU_MAX_ROOMS` | 200 |
| Storage | `SETU_DB` | `data/setu.db` |
| Timing runs | `SETU_NO_CACHE` (skip the translation and voice cache) | off |
| Web app | `NEXT_PUBLIC_SETU_API` (backend URL) | same host, port 8000 |

| Service | Address |
|---|---|
| Web app | `http://localhost:3000` |
| Backend and call sockets | `http://localhost:8000` (`/ws/rooms/{code}`) |

Every Sarvam call's estimated cost is logged to `runs/ledger.jsonl`.

### Phones and other laptops

<details>
<summary><strong>Serve Setu on your local network</strong></summary>
<br />

Browsers only open the microphone over https, so serve both sides with a self-signed certificate
for your LAN address (here 10.124.0.108; also add it to `allowedDevOrigins` in `web/next.config.ts`).

```sh
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout certs/lan-key.pem -out certs/lan.pem \
  -subj "/CN=setu-lan" -addext "subjectAltName=IP:10.124.0.108,IP:127.0.0.1,DNS:localhost"
uv run uvicorn setu.app:app --host 0.0.0.0 --port 8000 \
  --ssl-keyfile certs/lan-key.pem --ssl-certfile certs/lan.pem
cd web && npm run dev -- --hostname 0.0.0.0 --port 3000 --experimental-https \
  --experimental-https-key ../certs/lan-key.pem --experimental-https-cert ../certs/lan.pem
```

On each device, first open https://10.124.0.108:8000/health and accept the certificate warning
(otherwise the call socket is refused silently), then open https://10.124.0.108:3000.

</details>

### Deploy on a server

Docker Compose runs the API, the web app and nginx, with a free Let's Encrypt certificate (browsers
need https for the microphone). Any Linux server with Docker works; we use Oracle Cloud's free
1 GB AMD VM. The prebuilt images are x86 only, so on ARM use `BUILD=1`.

1. Open ports 80 and 443 to the internet. On Oracle Cloud: the subnet's security list, plus the
   VM's own firewall (`sudo firewall-cmd --permanent --add-service=http --add-service=https &&
   sudo firewall-cmd --reload` on Oracle Linux).
2. Install Docker, clone the repo and put `SARVAM_API_KEY=...` in `.env`.
3. Start it. Without a domain, `<your-ip-with-dashes>.sslip.io` points at your IP:

```sh
DOMAIN=203-0-113-7.sslip.io deploy/up.sh    # EMAIL=you@example.com for expiry notices
```

GitHub Actions builds the two images (`.github/workflows/images.yml`), so even a 1 GB server only
downloads and runs them; add a few GB of swap there. `BUILD=1 deploy/up.sh` builds on the server
instead (needs about 3 GB of memory). The server stops calling Sarvam once it has spent
`SETU_BUDGET` credits in total (default 25, counted across restarts in the `/data` volume). To
update by hand: `git pull`, then run `deploy/up.sh` again.

nginx serves the web app at `/setu` and the API at `/setu-api` (the web image is built with
`basePath: /setu`), and redirects old links such as `/home` and `/c/<code>` there. Any other
unknown address shows `deploy/404.html`. Other apps can share the server: an nginx `location` in `~/setu/sites/<app>.location` (a path on this domain)
or a `server` block in `~/setu/sites/<app>.conf` (their own domain).

**Continuous deploy.** After every image build on `main`, GitHub Actions connects to the server
and runs `deploy/cd.sh`, which fetches `deploy/` and runs `up.sh`; only changed containers restart.
The key it uses can run nothing else. One-time setup:

```sh
ssh-keygen -t ed25519 -N '' -f deploy-key                     # on your machine
sudo install -m 755 deploy/cd.sh /usr/local/bin/setu-cd       # on the server, then add to ~/.ssh/authorized_keys:
# restrict,command="DOMAIN=<domain> SETU_DIR=$HOME/setu /usr/local/bin/setu-cd" <contents of deploy-key.pub>
gh secret set DEPLOY_KEY < deploy-key                         # back on your machine
ssh-keyscan -t ed25519 <server-ip> | gh secret set DEPLOY_KNOWN_HOSTS
gh variable set DEPLOY_HOST --body opc@<server-ip>
```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Features

| Feature | What it does |
|---|---|
| **Simultaneous translation** | Pieces are cut by the GRU model, translated in parallel and spoken in order while the speaker goes on (Hindi, Bengali and English; the other 8 languages are translated a sentence at a time) |
| **Whole-sentence revision** | When the sentence ends it is retranslated whole; captions and the call record show the corrected version |
| **Speaker cue** | The speaker sees where their words are: *"Dida is hearing you, translating the rest"*. It never asks them to wait |
| **Self-corrections** | "1.5 lakh. No no, 2 lakh" keeps 2 lakh, even when the correction is its own sentence |
| **Spoken times and Indian amounts** | 7:15 → *सवा सात बजे* / *সোয়া সাতটায়*; amounts grouped as ₹2,00,000 |
| **Gender** | "Translate me as a woman / a man" goes to Sarvam Translate and to the Bulbul voice |
| **Interface in Hindi and Bengali** | The join screen changes language as you pick it; the call screen follows your call language |
| **Instant short replies** | "ठीक है", "আচ্ছা", "okay": translation and voice are kept after the first time |
| **Test clips** | Sentences you can play into any call, so one person can try it: recorded for Hindi, Bengali and English, voiced by Bulbul for the other 8 |
| **Dashboard** | Calendar of calls and check-ups, who is due a call, past calls with summaries, join by code or link |
| **Same-language calls** | If both speak the same language, the call is plain audio with captions and no translation |
| **Credit safety** | Per-call and per-process caps, a cost ledger, and a free demo mode for development |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Usage

Start a call, share the link, and talk. Each person picks their language when they join.

<table>
<tr>
<td width="50%"><img src="docs/images/join-hindi.png" alt="The join screen in Hindi: name, language, gender and read-aloud switch"></td>
<td width="50%"><img src="docs/images/call-bengali.png" alt="A call in Bengali: the other person's orb, captions, and the cue 'Arjun is hearing you, translating the rest'"></td>
</tr>
<tr>
<td align="center">Joining in Hindi</td>
<td align="center">On the call in Bengali (demo mode), while speaking</td>
</tr>
</table>

These are real outputs from recorded test clips over real Sarvam:

| Someone says | The other person hears |
|---|---|
| *"বাবা আজ ওষুধ খায়নি, তুমি একটু মনে করিয়ে দিও।"* (Bengali) | "Father hasn't taken the medicine today, please remind him." |
| *"…the train leaves at seven fifteen in the morning."* (to Bengali) | *"ট্রেনটি সকাল সোয়া সাতটায় ছাড়বে।"* (shown as 7:15, spoken this way) |
| *"…দেড় লাখ টাকা লাগবে, না না, দুই লাখ।"* (Bengali, to Hindi) | *"…2,00,000 रुपये चाहिए"*: only the corrected amount |
| *"…मंगलवार को पाँच बजे, नहीं नहीं, छह बजे चेकअप है।"* (Hindi, to English) | "…checkup is on Tuesday at 6 o'clock" |

### How a call works

```mermaid
flowchart LR
    A["You talk<br/>in Bengali"] --> B["Words stream<br/>as you speak"]
    B --> C["The cut model finds<br/>a safe place to cut"]
    C --> D["That piece is<br/>translated"]
    D --> E["Grandson hears it<br/>in English"]
    B -. "you keep talking" .-> C
    E -. "you see: hearing you,<br/>translating the rest" .-> A
```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## How it works

```mermaid
flowchart LR
  subgraph A["Browser A"]
    MIC["Mic, 80 ms frames<br/>voice gate"]
  end
  subgraph S["Setu server: one CPU process"]
    STT["Saaras streaming STT"] -- partial words --> GRU["GRU cut model<br/>+ veto rules"]
    GRU -- piece --> TR["Translate pieces<br/>in parallel"]
    TR --> ORD["Commit in order<br/>+ revision"] --> G["Number and<br/>time guards"] --> TTS["Bulbul streaming voice"]
  end
  subgraph B["Browser B"]
    SPK["Captions + voice"]
  end
  MIC -- WebSocket --> STT
  TTS -- WebSocket --> SPK
```

1. The browser sends 80 ms microphone frames over one WebSocket, only while you speak.
2. Saaras streams partial words. The **GRU cut model** scores each word: can the words so far be
   translated on their own without the rest changing their meaning?
3. A cut must also pass three rules: never end on words like अपना, सिर्फ, নিজের, "just"; never cut inside
   a verb ("बंद | करवा दिया"); in Hindi and Bengali, end on a verb or punctuation.
4. Each piece is translated at once, in parallel with the next. A worker commits them in order, with a
   deadline, so one slow request can't stall the call.
5. Numbers and times are fixed in code, then Bulbul streams the voice on a socket kept open for the call.

The model was trained on alignment-based labels: a cut is safe if no word after it is translated
before a word ahead of it (mBERT word alignment, as in awesome-align, over IndicTrans2 translations).
More detail, with diagrams: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Every experiment,
including the ones that failed: [`log.md`](log.md).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Sarvam APIs used

| Product | Where |
|---|---|
| **Saaras** (`saaras:v4`, streaming) | Live speech-to-text in all 11 languages; its partial words feed the cut model |
| **Sarvam Translate** (`sarvam-translate:v1`) | Into the 10 Indian languages: fully native script for elders, with the speaker's gender |
| **Mayura** (`mayura:v1`) | Into English |
| **Bulbul** (`bulbul:v3`, streaming) | Translated voice, `shubh` or `ishita` to match the speaker |
| **Sarvam 105B** via **Token Factory** (`/v1/chat/completions`) | The summary after each call, reasoning off |
| **Sarvam Prism** (`sarvam-prism`, Decisions API) | After each call: did everyone sound well, ordinary or worried, with a calibrated probability (kept only above 0.5) |
| **Document AI** (`sarvam-vision-v1`) | Share a photo in a call (a prescription, a letter): its text is read, translated and shown to the other person, and kept in the call's notes |
| **Dictate** (`/v2/dictate`) | Speak a plan item instead of typing it; comes back as finished text in your language |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Project structure

| Path | Contents |
|---|---|
| `src/setu/rooms.py` | Rooms and the live pipeline: cut, translate, commit in order, voice, speaker cue |
| `src/setu/policy.py`, `src/setu/laal.py` | The cut policy, its veto rules, and the GRU model in numpy |
| `src/setu/guard.py` | Self-corrections, spoken times, Indian grouping, translator clean-up |
| `src/setu/engines.py`, `src/setu/sarvam.py` | Sarvam clients, cost ledger, caches, and the free demo engine |
| `src/setu/app.py`, `store.py`, `diary.py` | API, accounts, calendar, call records, summaries |
| `models/laal.npz` | Trained cut model weights |
| `web/` | Next.js app: landing page, dashboard, call screen |
| `spike/laal/` | Labelling, training and offline evaluation of the cut model |
| `tests/` | Tests and the WebSocket latency benchmark |
| `docs/` | Architecture, demo script, images |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Testing and evaluation

```sh
SETU_MOCK=1 uv run python tests/test_room_mock.py   # a two-person call, end to end, no credits
uv run python tests/test_numbers.py                 # corrections, spoken times, Indian grouping
uv run python tests/test_cuts_real.py               # early cuts on 12 real Saaras partial streams
SETU_MOCK=1 uv run python tests/test_accounts.py    # accounts, calendar, call records
uv run python tests/bench_ws.py                     # real latency over WebSockets (~1 credit per clip)
```

**Cut model.** Offline replay of 12 real recorded clips × 2 target languages; quality is chrF of the
spoken pieces against the whole-sentence translation:

| Setting | First piece vs speech end | Quality (chrF) | Pieces per sentence |
|---|---|---|---|
| Hand rules (first version) | −1.33 s | 65.1 | 2.58 |
| GRU alone, threshold 0.5 | −1.32 s | 69.4 | 2.62 |
| GRU + veto, 0.6 | −1.03 s | 78.4 | 1.96 |
| **GRU + veto + verb-end, 0.6 (live)** | +0.88 s | **88.8** | 1.42 |
| Wait for the whole sentence | +0.96 s | 100 | 1 |

`tests/test_cuts_real.py` replays the real partial transcripts through the shipped model. In 11 of
24 Hindi, Bengali and English directions, the first piece goes to translation before the speaker
stops: "Mom, I booked your tickets" 1.73 s early, "दादी डॉक्टर ने बोला है" 2.26 s early. The other
sentences wait for their end, as does the Bengali one that corrects its own amount ("দেড় লাখ … না না,
দুই লাখ").

On held-out text the GRU has test AUC 0.784 and cuts 2.40 words behind the speaker with 27.9% unsafe
cuts, against 3.32 words and 41.5% for the hand rules.

**End to end.** Recorded speech streamed over Setu's own WebSockets in real time, with the translated
voice recorded on the other side (cache off). Seconds after the speaker stopped:

| Clip | Direction | Final transcript | Translated voice starts | Voice ends |
|---|---|---|---|---|
| en_00 (2 sentences) | English → Bengali | +0.44 | **−0.55** | +4.31 |
| bn_03 | Bengali → English | +0.54 | +1.77 | +4.17 |
| hi_00 | Hindi → Bengali | +0.59 | +2.31 | +7.94 |
| bn_02 | Bengali → Hindi | +0.56 | +2.35 | +5.74 |

| Part | Result |
|---|---|
| The 8 other languages, live (one call each, heard in English) | all work: Saaras → Sarvam Translate → Bulbul; English voice starts −4.6 to +1.8 s after the speaker stops |
| Two-person call (demo engine) | pass: early pieces, revision, voice, speaker cue, same-language relay, third person refused |
| Numbers and times (18 cases, including look-alike negations) | all pass |
| Accounts, calendar, call records | pass |
| Cut model decision time | 0.99 ms median, 1.95 ms p95 on CPU |

Translation is the largest delay (0.6–1.5 s, varying run to run); Bulbul's first audio is 0.34 s.
Long Hindi and Bengali sentences with one verb at the end are still sent whole, because cutting them
earlier gave wrong translations.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Troubleshooting

<details>
<summary><strong>Starting Setu</strong></summary>
<br />

| Problem | Solution |
|---|---|
| `Setu needs uv` or `needs node` | Install the tool from the link printed, then run `./run.sh` again |
| `Port 8000 is already in use` | Stop what runs there, or `SETU_API_PORT=8100 SETU_WEB_PORT=3100 ./run.sh` |
| `Another next dev server is already running` | A dev server already runs in this folder; use it, or stop it first |
| `Put SARVAM_API_KEY=... in .env first` | `--real` needs a key in `.env`; plain `./run.sh` doesn't |
| `"cut_model": false` on `/health` | `models/laal.npz` is missing; pull the repository again. Setu falls back to simpler rules |

</details>

<details>
<summary><strong>During a call</strong></summary>
<br />

| Problem | Solution |
|---|---|
| "Setu needs your microphone" | Allow the microphone in the browser bar, then reload |
| "Can't open the microphone on this address" | Use `localhost`, or https on a LAN address (see [Phones and other laptops](#phones-and-other-laptops)) |
| A phone can't join over the LAN | Open `https://<ip>:8000/health` once on that phone and accept the certificate |
| The other person hears themselves | Use headphones on at least one side; laptop speakers can feed back into the mic |
| Captions are the same sample sentences | That's demo mode; start with `./run.sh --real` |
| Translation stops mid-call | The call reached `SETU_ROOM_BUDGET` credits; raise it and start a new call |

</details>

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## References

### Simultaneous translation

| Reference | Relevance to Setu |
|---|---|
| Ma et al., [_STACL: Simultaneous Translation with Implicit Anticipation and Controllable Latency_](https://arxiv.org/abs/1810.08398), ACL 2019 | The wait-k baseline ("every 4 words") we compared against |
| Zhang et al., [_Learning Adaptive Segmentation Policy for Simultaneous Translation_](https://aclanthology.org/2020.emnlp-main.178/), EMNLP 2020 | Cutting at meaning units instead of a fixed lag |
| Papi et al., [_Over-Generation Cannot Be Rewarded: Length-Adaptive Average Lagging_](https://arxiv.org/abs/2206.05807), 2022 | LAAL, the latency measure behind the cut model's name |

### Models and labels

| Reference | Relevance to Setu |
|---|---|
| Cho et al., [_Learning Phrase Representations using RNN Encoder–Decoder_](https://arxiv.org/abs/1406.1078), EMNLP 2014 | The GRU |
| Devlin et al., [_BERT_](https://arxiv.org/abs/1810.04805), NAACL 2019 | Multilingual BERT embeddings for word alignment |
| Dou and Neubig, [_Word Alignment by Fine-tuning Embeddings on Parallel Corpora_](https://arxiv.org/abs/2101.08231), EACL 2021 | awesome-align's extraction, used to label safe cuts |
| Gala et al., [_IndicTrans2_](https://arxiv.org/abs/2305.16307), TMLR 2023 | Offline translations for labelling and evaluation (not used at runtime) |
| Popović, [_chrF: character n-gram F-score_](https://aclanthology.org/W15-3049/), WMT 2015 | Quality of spoken pieces against whole sentences |

### Sarvam

| Reference | Relevance to Setu |
|---|---|
| [Sarvam API documentation](https://docs.sarvam.ai) | Saaras streaming STT, Sarvam Translate, Mayura, Bulbul streaming TTS, Sarvam 105B |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

---

## Acknowledgments

- Sarvam AI, for the APIs and the Year-End Hackathon
- The authors of the work listed under [References](#references)
- [Best-README-Template](https://github.com/othneildrew/Best-README-Template), the structure of this page

<p align="right">(<a href="#readme-top">back to top</a>)</p>
