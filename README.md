# <img src="docecho/web/mark.svg" width="36" alt=""> DocEcho

**Ask your files. Follow the evidence.**

DocEcho runs document chat on your Windows PC. Ask a question across PDFs, scans and Office files, then open a numbered citation to read the source. Once dependencies and models are installed, you can disconnect from the internet. No API key required.

**[▶ Watch How RAG works · 5:09](https://raw.githubusercontent.com/mukeshmadipelly/docecho/main/docs/DocEcho-RAG.mp4)** · [Download MP4 · 67 MB](docs/DocEcho-RAG.mp4) · [English captions](docs/DocEcho-RAG.vtt) · [Architecture and design choices](docs/RAG-Architecture.md)

How can a model answer a question about a file it has never seen? Learn why DocEcho prepares documents once, combines two search methods and checks the answer against numbered passages. The last 29 seconds show one question from a saved chat.

[![Watch How RAG works. From files to a cited answer](docs/DocEcho-RAG-Poster.jpg)](https://raw.githubusercontent.com/mukeshmadipelly/docecho/main/docs/DocEcho-RAG.mp4)

## Quick start

Install Python 3.12 and [Ollama](https://ollama.com/download/windows) for Windows. In PowerShell, download the models once.

```powershell
git clone https://github.com/mukeshmadipelly/docecho.git
cd docecho
ollama pull qwen3:4b-instruct
ollama pull all-minilm
& ".\Start DocEcho.cmd"
```

For a first chat, add [02-Delivery.pdf](evals/lumacart/02-Delivery.pdf) and ask **“What is the standard delivery period?”** Open the citation and compare the answer with page 1. The citation number can vary. You can skip Ollama if you only need keyword search or prefer LM Studio.

![DocEcho workspace](docs/workspace.jpg)

## Get started

1. On first use, double-click **Start DocEcho.cmd**. The launcher opens a one-time setup page for `owner`. Enter a password of 12–256 characters twice to sign in and access existing chats. Reopen the launcher if the link expires after 15 minutes. Use **DocEcho Accounts.cmd** to create additional accounts or reset a forgotten password.
2. Double-click **Start DocEcho.cmd** and sign in at [DocEcho](http://127.0.0.1:8765/) on this PC. Leave the server running while working. Sign out before handing the computer to another person. Sessions expire after eight hours.
3. Use **Add files** or drag files into a chat. **Search** shows passages without calling a chat model. Click **Files** to see what was imported.
4. The Windows launcher starts a missing Ollama server if installed in its default location. Use **Settings → Refresh** to see detected models. DocEcho prefers **qwen3:4b-instruct** for chat and **all-minilm:latest** for embeddings unless you saved other settings. Choose **qwen3:1.7b** for faster answers when memory is tight. Confirm the composer says **Chat**. You can mix the two runtimes.
5. Ask a question. Open a numbered reference to inspect its passage. Look at the search steps under the answer to see retries, memory compaction or keyword fallback. Use **New chat** for a separate set of files and memory.

The first install on a new PC requires Python 3.12 and internet access for packages, or locally staged wheels. The launcher installs into `%LOCALAPPDATA%\DocEcho\venv`. It never downloads chat or embedding models. The OCR package includes its own recognition models.

### Team policies

1. Run **DocEcho Policies.cmd** to open the local policy folder. Place only PDFs approved for every DocEcho account there. The folder starts empty. Private uploads never appear here.
2. In a chat, choose **Files → Team policies**, select the PDFs and choose **Add selected**. Each PDF can be up to 25 MB. Scanned pages use automatic OCR.
3. Chat normally. Accounts keep separate file IDs, private notes, history and query caches. Identical policy PDFs reuse extracted pages and a vector index for each embedding model while another copy exists.

Each chat keeps a snapshot. Replacing or withdrawing the original PDF affects future imports. Existing chats keep the version they used. Start a fresh chat for a revised policy. Removing any attached file also clears the messages and memory in that chat.

### Voice controls

- Choose the speaker beside a chat answer to hear it. Select it again to stop. DocEcho uses a browser voice marked [local](https://developer.mozilla.org/en-US/docs/Web/API/SpeechSynthesisVoice/localService). If none is exposed, Windows can synthesize up to 5,000 characters through the authenticated local server. Audio stays in memory.
- For English dictation on a new Windows x64 PC, run **Install DocEcho Voice.cmd** once while online. The installer verifies the SHA-256 hashes of the [Whisper.cpp CPU build](https://github.com/ggml-org/whisper.cpp/releases/tag/b5907) and [base.en model](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-base.en.bin). It stores both in `%LOCALAPPDATA%\DocEcho\voice`. No browser extension, language pack or API key is needed.
- Click the microphone, grant microphone permission and speak. Click Stop or wait 30 seconds. Review the draft and click Send. Cancel or press Escape to discard it. The browser converts the recording to 16 kHz mono PCM and sends it to the authenticated loopback endpoint. Audio stays in memory. A two-thread CPU process loads the model on demand and exits after each request. Only one transcription runs at a time. If you cancel after transcription starts, the result is discarded and the local process may finish in the background.
- Changing chats, hiding the tab or signing out stops playback and cancels dictation. DocEcho does not record continuously or submit transcripts automatically.

### Ollama

The recommended setup pairs [Qwen3 4B Instruct](https://ollama.com/library/qwen3:4b-instruct) with MiniLM. On a 16 GB laptop, start with a 4,096-token context and one generation at a time. The launcher can keep two models resident so embedding and answer generation can alternate without repeatedly reloading weights. Set `DOCECHO_START_OLLAMA=0` to opt out of auto-start.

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
- DocEcho checks the signed-in account before listing chats or accessing files, progress and answers. Passwords are stored as salted scrypt verifiers. The browser keeps the session token in tab storage. Older installations may still use `%LOCALAPPDATA%\DocuMind\data`.
- Local data remains unencrypted. Anyone with access to the Windows data directory can read the files or reset passwords. Keep the Windows account private and the service on loopback. Local deletion is not secure erasure.
- Each chat has its own files, messages, summary, and query cache entries. Removing one file clears that chat’s messages and summary because they can contain quotes from the file. Deleting a chat removes it and its indexes. Neither action deletes the original files.
- Model calls use fixed loopback addresses, no redirects and no environment proxies. The app disables LangSmith tracing and ONNX Runtime telemetry. For an independent offline check, disconnect the network and try a question after loading the models.

For the first question in a chat, a simple duration lookup can skip the model queue when one complete sentence matches the requested terms and unit in the local keyword results. The quote goes through the usual citation checks. For ambiguous matches DocEcho uses the model. A matching sentence can miss exceptions elsewhere in a policy, so check the source before acting.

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

**Retrieval.** SQLite FTS5 creates a keyword index at upload. When an embedding model is selected, the browser requests one background build after the upload batch. You can submit a question during indexing. It waits for the same build before retrieval. The question route also indexes missing files on demand. The app embeds sentence groups in batches, detects topic shifts using cosine similarity, and keeps chunks within their page and a hard size limit. Mean vectors go into embedded Qdrant. Reciprocal rank fusion combines keyword and vector results. The last 128 query embeddings are cached in memory, scoped by chat and model. Changing the embedding model name triggers reindexing. A failed embedding request falls back to keywords. Answers are never reused from cache.

**Agent.** LangGraph resolves follow-ups, searches, checks term coverage and similarity, and tries one alternate query for weak chat results. Each pass returns up to 32 candidates for Chat. Lexical maximal marginal relevance rewards rare query terms and new coverage while penalizing repeated words across passages. Focused questions take up to five passages. Broader requests take up to eight. Comparisons and summaries prioritize distinct files and divide the available space across passages. Large collections can still lose details. Search mode keeps the original ranking. A valid citation number does not prove a claim.

**Memory.** Chat turns stay on disk. Before older turns leave the recent window, the model summarizes named facts, constraints, decisions and open questions. The summary and cutoff are saved with the successful answer. The next prompt can include recent turns, that summary and a related earlier turn. Search-only results are excluded from memory. The history icon shows the current summary. Prompt budgeting estimates token use from UTF-8 length, reserving space for output and instructions. It is approximate and depends on the model tokenizer.

**Concurrency.** One Uvicorn process owns the vector store. Up to 12 chat mutations can run or wait, with one per chat. Conflicts return 409 and overload returns 429. One importer serializes PDF/OCR work. The default allows one model call at a time to limit memory spikes. Set `DOCECHO_PARALLEL` to 2–4 before startup only if your hardware and runtime can sustain it. Model HTTP timeouts are 120 seconds per operation. Indexing and large OCR jobs can take several minutes. Keep a single server worker. This is a local library, not a multi-user deployment.

## Reading and copying replies

Chat renders headings, bold and italic text, lists, inline code and fenced blocks locally. Select a numbered citation to inspect the original passage. **Copy answer** copies plain prose without Markdown formatting or citation buttons. To get a reusable draft, try “Write a copy-paste invitation based on this file.” When the model returns a text block, **Copy text** copies just that block. **Copy code** preserves code indentation. If your device syncs clipboard history, copied text may leave the device through that service.

While you wait, the chat shows the current processing stage and elapsed time. DocEcho holds each draft until the citation and number checks finish. It can retry or withhold the answer before any generated text appears.

Turn on **Settings → Preload Ollama chat model on open** to load the selected model and context with an empty request when DocEcho opens. This is optional because the model uses RAM while idle. Warm-up skips active work and keeps the model loaded for five minutes. LM Studio manages its own model loading.

## Spreadsheet calculations

Upload a CSV or XLSX with headers on the first nonempty row. In Chat, use the actual column headers in questions like these.

- “Total Revenue by Department”
- “Which department has the highest total Revenue?”
- “Average Revenue in sales.xlsx/June”
- “Count Region” or “Minimum Units”

DocEcho runs fixed DuckDB calculations in memory with external file access disabled. It sends no spreadsheet values to a generative model for these calculations. Click the citation for the sheet, column range and number of included values. A range can include gaps. CSV uses logical record numbers. Excel uses worksheet row numbers. Previously imported workbooks lack structured rows. Import those files in a new chat to keep the old history.

Sum, average, minimum and maximum accept plain decimal values with up to eight decimal places and optional comma thousands separators. Count counts nonempty values. Empty cells and formulas without cached results are skipped. Averages display up to eight decimal places. Results include up to 100 groups and preserve ties. Use a single rectangular table per sheet without subtotal rows. Filters, formulas, joins and free-form spreadsheet questions fall outside this calculation feature. Other questions may use ordinary document retrieval.

## Guardrails and evaluation

Chat mode removes lines matching common instruction overrides or fake system messages before passing excerpts to the model. Search still exposes the original text for inspection. The answering model receives no execution tools. Each span ending in citations is checked against those excerpts for numbers, common dates, times, identifiers and certain names found in other excerpts. Unsupported trailing text triggers a retry. A draft may cite its sources together at the end. DocEcho requests one correction, then withholds unverifiable output. When the model signals insufficient evidence, the app displays a standard refusal. Look below the answer for the steps taken.

These checks are heuristics. They can miss disguised instructions, incorrect relationships and misleading citations. They may also reject legitimate calculations or reformatted dates. Inspect the source before relying on an answer. The judge runs only during evaluation.

The [bundled comparison](evals/report.html) is an earlier snapshot. Run the commands below to generate a current report with answers and judge explanations. The [golden cases](evals/golden.json) use fictional files under evals/docs. The runner uses an isolated temporary library, real FastAPI routes and loopback inference. Each question gets a fresh chat except one explicit follow-up. A separate private chat holds a canary phrase. Reports contain synthetic text and are saved alongside the code. Never replace these fixtures with private files in a synced folder.

### Recorded results

| Chat model | Reference checks | Expected sources cited | LLM only | Median time |
|---|---:|---:|---:|---:|
| Qwen3 4B Instruct | 10/10 | 8/8 | 8/8 | 7.71 s |
| Qwen3 1.7B (prior run) | 10/10 | 8/8 | 8/8 | 3.82 s |
| Qwen2.5 1.5B (prior run) | 9/10 | 7/8 | 7/7 | 2.99 s |

Times include on-demand indexing on a 16 GB Intel i5-1135G7 laptop. Only the 4B model was rerun with the new ranking. The two prior runs were rescored from their saved answers. Timing across these runs is not a controlled comparison. Two questions deliberately lack evidence. A rule handles both expected and actual refusals, including the unnecessary refusal by the 1.5B model. Only substantive answers to answerable questions receive LLM grades. Combined success requires every applicable check and the verdict to pass.

The [retrieval suite](evals/retrieval.py) adds 90 evidence checks using ten synthetic projects, an XLSX workbook and a scanned badge list. It uses real OCR and embeddings, with no generative model calls. On this laptop, top-three coverage rose from 73/90 to 88/90, while total passages fell from 718 to 540. Overall evidence coverage stayed at 88/90. OCR read “Ivory” as “lvory” in the two misses. Run `python -m evals.retrieval` and then `python -m evals.report` to refresh the local report. Fonts and OCR results can vary across systems.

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
node --test tests/reply.test.mjs tests/voice.test.mjs
& $py -m uvicorn docecho.server:app --host 127.0.0.1 --port 8765 --no-access-log
```

For a fresh developer environment, install requirements.txt and pytest first. Set `DOCECHO_DATA` to override the storage directory. Use a short local, non-synced path on Windows to keep SQLite and Qdrant paths within filesystem limits.
