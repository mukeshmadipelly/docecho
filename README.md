# <img src="docecho/web/mark.svg" width="36" alt=""> DocEcho

**Ask your files. Follow the evidence.**

DocEcho runs document chat on your Windows PC. Ask a question across PDFs, scans and Office files, then open a numbered citation to read the source. Once dependencies and models are installed, you can disconnect from the internet. No API key required.

**[▶ Watch the narrated demo · 1:58](docs/demo.mp4)** · [Download MP4](https://github.com/mukeshmadipelly/docecho/raw/refs/heads/main/docs/demo.mp4) · [English captions](docs/demo.vtt)

[![Two answers traced to different project documents in DocEcho](docs/answer.jpg)](docs/demo.mp4)

The recording uses Qwen3 4B and three fictional files. It covers a superseded date, a follow-up, a two-file question and a missing fact. Narration is synthesized locally. Waiting times are shortened.

## Quick start

Install Python 3.12 and [Ollama](https://ollama.com/download/windows) for Windows. In PowerShell, download the models once.

```powershell
git clone https://github.com/mukeshmadipelly/docecho.git
cd docecho
ollama pull qwen3:4b-instruct
ollama pull all-minilm
& ".\Start DocEcho.cmd"
```

For a first question, add [launch.md](evals/docs/launch.md) and [archive.md](evals/docs/archive.md) together. Ask **“What is the approved launch date for Project Juniper?”** and open the citation. You can skip Ollama if you only need keyword search or prefer LM Studio.

![DocEcho workspace](docs/workspace.jpg)

## Get started

1. Double-click **Start DocEcho.cmd**. It opens [DocEcho](http://127.0.0.1:8765/) on this PC. Leave the server running while working. If it is already running, the launcher reopens it.
2. Use **Add files** or drag files into a chat. **Search** shows passages without calling a chat model. Click **Files** to see what was imported.
3. The Windows launcher starts a missing Ollama server if installed in its default location. Use **Settings → Refresh** to see detected models. DocEcho prefers **qwen3:4b-instruct** for chat and **all-minilm:latest** for embeddings unless you saved other settings. Choose **qwen3:1.7b** for faster answers when memory is tight. Confirm the composer says **Chat**. You can mix the two runtimes.
4. Ask a question. Open a numbered reference to inspect its passage. Look at the search steps under the answer to see retries, memory compaction or keyword fallback. Use **New chat** for a separate set of files and memory.

The first install on a new PC requires Python 3.12 and internet access for packages, or locally staged wheels. The launcher installs into `%LOCALAPPDATA%\DocEcho\venv`. It never downloads chat or embedding models. The OCR package includes its own recognition models.

### Ollama

The demo pairs [Qwen3 4B Instruct](https://ollama.com/library/qwen3:4b-instruct) with MiniLM. On a 16 GB laptop, start with a 4,096-token context and one generation at a time. The launcher can keep two models resident so embedding and answer generation can alternate without repeatedly reloading weights. Set `DOCECHO_START_OLLAMA=0` to opt out of auto-start.

The launcher uses an existing Ollama server when available. To start your own server in [Ollama local-only mode](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features), close the tray app and run these commands in a separate PowerShell window.

```powershell
$env:OLLAMA_NO_CLOUD = "1"
$env:OLLAMA_HOST = "127.0.0.1:11434"
ollama serve
```

DocEcho uses 127.0.0.1 on port 11434. Models marked as remote or named with “cloud” are filtered out. A loopback connection by itself cannot guarantee what a separately managed runtime does.

### LM Studio

Download the model files and runtime first. In the Developer tab, start the [local server](https://lmstudio.ai/docs/developer/openai-compat) on port 1234 with network sharing off and no API authentication. Load a chat model and optionally an embedding model. Match the context window setting to the loaded chat model. See [offline operation](https://lmstudio.ai/docs/app/offline).

## Privacy and storage

- Files travel from the browser to the Python process over loopback. The app saves extracted text, file metadata, vectors and conversation history in `%LOCALAPPDATA%\DocEcho\data`. Original file bytes are not archived. The browser stores model preferences. Keep original documents away from synced folders if you want them kept local.
- This is an unencrypted local app without a user login. Use a private OS account. It is not intended for shared PCs, LAN exposure or regulated production use. Local deletion is not secure erasure.
- Each chat has its own files, messages, summary, and query cache entries. Removing one file clears that chat’s messages and summary because they can contain quotes from the file. Deleting a chat removes it and its indexes. Neither action deletes the original files.
- Model calls use fixed loopback addresses, no redirects and no environment proxies. The app disables LangSmith tracing and ONNX Runtime telemetry. For an independent offline check, disconnect the network and try a question after loading the models.

## How it works

```mermaid
flowchart LR
  A[Local files] --> B[Extract text or OCR]
  B --> C[SQLite keyword index]
  B --> D[Semantic chunks and local Qdrant]
  Q[Question and chat memory] --> E[LangGraph]
  E --> F[Hybrid retrieval]
  C --> F
  D --> F
  F --> G{Coverage}
  G -->|Weak, retry once| E
  G -->|Ready or retry used| H[Local model]
  H --> I[Citation checks]
  I --> J[Answer or abstention]
```

**Extraction.** Text-based PDFs use PDFium. Image-only pages, short pages containing images, PNG, JPEG, BMP and WebP use RapidOCR. For mixed PDFs, enable **Force OCR** before import. Check transcriptions against the original, especially small print, tables and handwriting. Blank pages are skipped. DOCX paragraphs and tables, XLSX cached values, and UTF-8 TXT, Markdown, CSV and LOG files are supported. Office layouts are flattened. Limits include 25 MB per file, 200 PDF pages and one million extracted characters. Import trusted files.

**Retrieval.** SQLite FTS5 gives immediate keyword results. On the first query with an embedding model, the app embeds sentence groups in batches, detects topic shifts using cosine similarity, and keeps chunks within their page and a hard size limit. Mean vectors go into embedded Qdrant. Reciprocal rank fusion combines keyword and vector results. The last 128 query embeddings are cached in memory, scoped by chat and model. Changing the embedding model name triggers reindexing. A failed embedding request falls back to keywords. Answers are never reused from cache.

**Agent.** LangGraph resolves follow-ups, searches, checks term coverage and similarity, and tries one alternate query for weak chat results. It supplies up to eight excerpts to the answer model. Summaries and comparisons sample passages across files, so they may omit details in long documents or large collections. Citations point to supplied excerpts. A valid citation number does not prove the claim. Always verify important answers.

**Memory.** Chat turns stay on disk. Before older turns leave the recent window, the model summarizes named facts, constraints, decisions and open questions. The summary and cutoff are saved with the successful answer. The next prompt can include recent turns, that summary and a related earlier turn. Search-only results are excluded from memory. The history icon shows the current summary. Prompt budgeting estimates token use from UTF-8 length, reserving space for output and instructions. It is approximate and depends on the model tokenizer.

**Concurrency.** One Uvicorn process owns the vector store. Up to 12 chat mutations can run or wait, with one per chat. Conflicts return 409 and overload returns 429. One importer serializes PDF/OCR work. The default allows one model call at a time to limit memory spikes. Set `DOCECHO_PARALLEL` to 2–4 before startup only if your hardware and runtime can sustain it. Model HTTP timeouts are 120 seconds per operation. Indexing and large OCR jobs can take several minutes. Keep a single server worker. This is a local library, not a multi-user deployment.

## Guardrails and evaluation

Chat mode removes lines matching common instruction overrides or fake system messages before passing excerpts to the model. Search still exposes the original text for inspection. The answering model receives no execution tools. A generated answer must cite at least one supplied excerpt. The validator rejects invalid source numbers and numbers absent from the cited text. DocEcho requests one correction, then withholds unverifiable output. When the model signals insufficient evidence, the app displays a standard refusal. Look below the answer for the steps taken.

These checks are heuristics. They can miss disguised instructions, incorrect relationships and misleading citations. They may also reject legitimate calculations or reformatted dates. Inspect the source before relying on an answer. The judge runs only during evaluation.

Open the [local comparison](evals/report.html) for answers and judge explanations. The [golden cases](evals/golden.json) use fictional files under evals/docs. The runner uses an isolated temporary library, real FastAPI routes and loopback inference. Each question gets a fresh chat except one explicit follow-up. A separate private chat holds a canary phrase. Reports contain synthetic text and are saved alongside the code. Never replace these fixtures with private files in a synced folder.

### Recorded results

| Chat model | Reference checks | Expected sources cited | Local judge | Median time |
|---|---:|---:|---:|---:|
| Qwen3 4B Instruct | 10/10 | 8/8 | 8/10 | 6.39 s |
| Qwen3 1.7B | 10/10 | 8/8 | 8/10 | 3.82 s |
| Qwen2.5 1.5B | 9/10 | 7/8 | 7/10 | 2.99 s |

Times include indexing on a 16 GB Intel i5-1135G7 laptop. Two questions deliberately lack evidence. The judges penalized both correct refusals. Only the eight answerable questions count toward source coverage.

To reproduce, install the two additional models and run these commands from the project directory. For upgrades that reuse an earlier installation, substitute the existing virtual environment path.

```powershell
ollama pull qwen3:1.7b
ollama pull qwen2.5:1.5b
$py = "$env:LOCALAPPDATA\DocEcho\venv\Scripts\python.exe"
& $py -X utf8 -m evals.run --model qwen3:4b-instruct
& $py -X utf8 -m evals.run --model qwen3:1.7b
& $py -X utf8 -m evals.run --model qwen2.5:1.5b
```

The deterministic checks require the expected document names in the first three results, correct citation coverage, expected text, no forbidden text, appropriate abstention and the relevant safety checks. Qwen2.5 grades both Qwen3 variants for correctness and evidence support. Qwen3 1.7B grades Qwen2.5. Check their reasoning against the reference, especially for refusals. The ten examples are a regression suite used during development. They cannot predict accuracy across your own documents.

## Development

See [the build plan](PLAN.md). Run from the project folder in PowerShell. Tests use synthetic documents, local OCR and simulated runtime responses.

```powershell
py -3.12 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt pytest
& $py -m pytest -q
& $py -m uvicorn docecho.server:app --host 127.0.0.1 --port 8765 --no-access-log
```

For a fresh developer environment, install requirements.txt and pytest first. Set `DOCECHO_DATA` to override the storage directory. Use a short local, non-synced path on Windows to keep SQLite and Qdrant paths within filesystem limits.
