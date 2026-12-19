# How RAG works

[Watch the 5:09 explainer](DocEcho-RAG.mp4) · [English captions](DocEcho-RAG.vtt) · [Run DocEcho](../README.md#quick-start)

**Retrieval-augmented generation (RAG)** lets a language model answer a question using information found at the moment you ask. The application looks up relevant material, adds it to the model's input and asks the model to write an answer. Changing that material does not require retraining the model.

| Stage | What goes in | What comes out |
| --- | --- | --- |
| Retrieve | A question and a searchable collection | A ranked set of passages |
| Augment | The question, instructions, selected passages and useful history | A prompt the model can read |
| Generate | That prompt | A proposed answer |

Those three steps define the idea. DocEcho adds local storage, two search methods, bounded retries and checks on the proposed answer. Other RAG systems can make different choices.

## 0:25 · Why prepare documents first?

A model can read only a limited amount of text in a request. This capacity is its **context window**. The question, instructions, excerpts, conversation and generated reply all compete for space. Sending everything can be reasonable for one short file. With many documents, full copies can exceed the window and add work to every request.

DocEcho pays some cost up front to build a reusable index. This makes repeated questions cheaper to process. The risk is that search may leave out the passage needed to answer correctly.

```mermaid
flowchart TB
  subgraph prepare["Prepare documents when imported"]
    A["File"] --> B["Read text and preserve page numbers"]
    B --> C["Group text into passages"]
    C --> D["SQLite · text and keyword index"]
    C --> E["Qdrant · vectors linked by passage ID"]
  end
  subgraph ask["Answer each question"]
    F["Question and relevant chat history"] --> G["Clarify the search query"]
    G --> H["Combine word and meaning matches"]
    H --> I{"Enough relevant evidence?"}
    I -->|Weak, once| J["Rephrase the search query"]
    J --> H
    I -->|Ready or already retried| K["Select excerpts within the context budget"]
    K --> L["Assemble prompt and draft a reply"]
    L --> M["Check claims against numbered sources"]
    M -->|Invalid, once| L
    M --> N["Save the supported reply or abstain"]
  end
  D --> H
  E --> H
```

## 0:49 · Ingestion and traceability

**Why a local server?** The browser handles interaction. [FastAPI](../docecho/server.py) gives the application a central place to check the signed-in account, chat ownership, upload limits and duplicates. It also coordinates work when several chats need the same hardware.

**Why extract by page?** [PDFium](../docecho/files.py) reads the text layer. If a page lacks readable text or appears to be an image with very little text, RapidOCR can recognize words in the rendered page. OCR costs more and may misread characters. Keeping the filename, page and extraction method lets a reader check the original.

## 1:17 · Chunking and embeddings

A **chunk** is a passage that can be retrieved independently. A short fragment can omit a condition. A long passage can surround the relevant sentence with unrelated material.

An **embedding** is a list of numbers that represents aspects of meaning. Comparing vectors can find related passages even when their wording differs. Proximity is a search signal, not a measure of truth.

DocEcho's [chunking code](../docecho/library.py) takes the following approach.

1. Group sentences into small units. Create a keyword index first, so text search is available while the semantic index builds.
2. When embeddings are configured, [MiniLM or another selected embedding model](../docecho/models.py) converts each unit into a normalized vector.
3. Start a new chunk when the page changes, adding a unit would exceed 1,050 characters, or the current text has at least 220 characters and similarity between adjacent units falls below 0.52.
4. Average the unit vectors for each finished chunk. Keep the same passage ID in the text and vector stores.

The thresholds balance context against search precision. They are choices in this repository. Page boundaries make citations clear but can split a rule that continues on the next page. Averaging vectors is inexpensive but can blur a small detail.

## 2:02 · Why use two indexes?

| Component | Why DocEcho uses it | Tradeoff |
| --- | --- | --- |
| SQLite with FTS5 | Keeps text, metadata and chat history locally. Word search is good for exact terms and identifiers. | Different wording can hide a relevant passage. |
| Local Qdrant | Finds vectors close to the question by cosine similarity. | Related ideas can still disagree on dates, quantities or exceptions. A second index needs storage and maintenance. |
| Shared passage ID | Turns a vector match back into readable text and a source page. | Both indexes must agree when a document changes. |

[Library.build_vectors](../docecho/library.py) writes the replacement vector collection before publishing the new passage rows. An imported file is a snapshot. Import the revised version to use changed content. A new chat preserves the old conversation. Removing an attached file clears messages and memory in its chat.

## 2:34 · What happens when someone asks?

[The browser](../docecho/web/app.js) sends the question, mode, selected models and context size to `POST /api/chats/{chat}/ask`. Files are already attached. The server reserves the chat and reports progress while work runs. The default configuration lets one model call run at a time to limit memory pressure. Other chats can wait.

[The agent](../docecho/agent.py) keeps recent turns, summarizes older ones in pairs when needed and can recall a related earlier exchange. This helps interpret follow-ups. Summaries can lose detail, so the prompt uses conversation history to resolve references and asks for factual support from document excerpts.

## 3:03 · Retrieval, ranking and retries

**Why embed the question with the same model?** Both vectors must use compatible coordinates for distance to make sense. DocEcho caches up to 128 recent query vectors by chat, model and query digest. A cache hit saves an embedding call. The app still searches the current index.

**Why combine ranks?** Word scores and vector similarity use different scales. DocEcho turns positions in each list into comparable contributions using `1 / (20 + rank)`, with ranks starting at zero. If the same passage appears on both lists, the contributions add.

**Why LangGraph?** A fixed sequence is enough for one search. [DocEcho's graph](../docecho/agent.py) includes a decision after retrieval. For ordinary questions, it checks semantic similarity and how many query terms appear among the leading passages. Weak matches can trigger one reworded search. A retry costs time and may change emphasis, so the graph stops after that attempt. A strong score still cannot guarantee the right passage was found.

**Why limit the final evidence?** Near-duplicates waste context. The selector favors relevance, coverage of uncommon terms and variety. It can select up to five passages for ordinary questions and eight for broad ones, subject to available room. If embeddings fail, the app can fall back to keyword search.

## 3:49 · Augmentation and generation

[The agent](../docecho/agent.py) filters suspicious lines and assembles two messages. The system message sets the rules. The user message carries the relevant history, numbered excerpts with file and page labels, and the actual question. Numbering keeps citations compact and lets the interface look up the exact passage later.

| Choice | Reason | Cost |
| --- | --- | --- |
| Small embedding model such as MiniLM | Encodes many text units efficiently and makes the question comparable to them. | A general model may miss specialist language. |
| Larger chat model such as Qwen3 4B | Combines the selected evidence into a readable answer. | Generation is often the slowest step on a CPU. |
| [Ollama or LM Studio](../docecho/models.py) | Runs installed models on the local computer and keeps requests on the loopback interface. | The machine must supply memory, compute and disk space. Local storage is unencrypted. |

The embedding model produces vectors. The search engine ranks them. The writing model reads the selected text. These are separate jobs.

## 4:21 · Checking the answer

[Guardrails](../docecho/guardrails.py) check citation ranges and compare details such as numbers, dates and identifiers with the passages cited for them. If the model signals insufficient evidence, the app can decline to answer. An invalid draft can get one correction attempt. If it still fails, the draft is withheld.

A **search retry** looks for different evidence. A **citation retry** asks for a better answer using the evidence already selected. The app waits for checks before displaying the finished reply. That adds latency but avoids showing a draft that is about to be rejected.

A matching number and valid citation cannot prove the conclusion. Search can miss a relevant rule, and a model can misunderstand a passage. This is why DocEcho saves the sources with the answer and opens the excerpt when a citation is clicked.

## 4:40 · One simple example

**Question** — What is the standard delivery period?

**Retrieved passage** — “Standard shipping takes 3 to 5 business days after dispatch.” [Delivery policy, page 1](../evals/lumacart/02-Delivery.pdf#page=1)

**Answer** — The standard delivery period is **3 to 5 business days after dispatch**.

The film reproduces this turn from a saved test using DocEcho's message components. The answer cites **[2]**, meaning the second excerpt in that response. It came from **page 1**. If you test with just the delivery PDF, the citation number may change.
