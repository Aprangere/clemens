# ClemENS

A chatbot that **centralises the information of the École Normale Supérieure (ENS – PSL)**.

At the ENS, useful information is scattered across the websites of the school, the Délégation Générale, the libraries and each department, plus PDF guides passed around at the start of the year. ClemENS gathers these sources in one place and answers students' and staff's questions about housing, studies, contacts and daily life, with links back to the source.

**Status:** proof of concept.

## How it works

ClemENS uses retrieval-augmented generation (RAG): it first finds the relevant passages in the collected documents, then asks a language model to answer from those passages only.

```mermaid
flowchart TB
    subgraph INDEX["1. Building the index (once, then after adding sources)"]
        S["Sources<br/>PDF and text files, ENS web pages"]
        C["Collection and cleaning<br/>PyMuPDF, BeautifulSoup, accent repair"]
        P["Passages<br/>about 400 tokens"]
        E["Embedding model<br/>multilingual-e5-base"]
        S --> C --> P --> E
    end

    DB[("Vector index<br/>ChromaDB")]
    E --> DB

    subgraph ASK["2. Answering a question"]
        Q["Question<br/>Streamlit interface"]
        QE["Embedding model<br/>multilingual-e5-base"]
        SEARCH["Search<br/>20 closest passages"]
        R["Reranker<br/>bge-reranker-v2-m3<br/>keeps the best 5"]
        CHOICE{"Which<br/>language model?"}
        L["Local model<br/>Qwen3-4B-Instruct, 4-bit"]
        A["API backup<br/>Groq, OpenRouter or other"]
        OUT["Answer with sources"]
        Q --> QE --> SEARCH --> R --> CHOICE
        Q -. "question" .-> R
        CHOICE -- "default with a GPU" --> L --> OUT
        CHOICE -- "key set, and no GPU,<br/>local failure or LLM_BACKEND=api" --> A --> OUT
    end

    DB --> SEARCH
```

Everything runs on your machine unless the API backup is used.

## Stack

| Layer | Choice |
|---|---|
| Language model | [Qwen3-4B-Instruct](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) (open weights, free), loaded in 4-bit with `transformers` and `bitsandbytes` |
| Free API backup | Groq (`qwen/qwen3.8-27b`, default), OpenRouter, or any OpenAI-compatible server |
| Search strategy | Embedding search, then reranking |
| Embeddings | [`intfloat/multilingual-e5-base`](https://huggingface.co/intfloat/multilingual-e5-base) (local) |
| Reranker | [`BAAI/bge-reranker-v2-m3`](https://huggingface.co/BAAI/bge-reranker-v2-m3) (local) |
| Vector store | ChromaDB (local) |
| RAG framework | LlamaIndex |
| Interface | Streamlit |
| Collection | PyMuPDF for PDFs, BeautifulSoup and requests for web pages |

## Install

You need Python 3.11. An NVIDIA GPU with about 8 GB of memory is recommended.

```bash
git clone https://github.com/Aprangere/clemens.git
cd clemens
python -m venv venv
# Windows: venv\Scripts\activate    macOS / Linux: source venv/bin/activate

# Windows with an NVIDIA GPU only: install the GPU build of PyTorch first
pip install torch --index-url https://download.pytorch.org/whl/cu128

pip install -r app/requirements.txt
```

## Run

```bash
streamlit run app/main.py
```

Run it from the project root, then open <http://localhost:8501>.

The first launch downloads the models (about 11 GB in total) and builds the search index in `app/index_db` from the texts stored in the repository. Later launches reuse both.

## Settings

No account or API key is needed to run locally. To change a setting, copy `app/.env.example` to `app/.env`.

| Setting | Purpose |
|---|---|
| `GROQ_API_KEY` | Enables the free API backup |
| `LLM_BACKEND` | `auto` (default), `local` or `api` |
| `LLM_MODEL` | Local language model |
| `LLM_API_MODEL`, `LLM_API_BASE`, `LLM_API_KEY` | API model and server (Groq by default; Ollama, vLLM or another provider also work) |
| `LLM_4BIT` | `0` loads the local model at 16-bit (needs more GPU memory) |
| `EMBED_MODEL` | Embedding model; each one gets its own index |
| `RERANK_MODEL` | Reranker; leave empty to disable it on small machines |
| `CHILD_SIZE` | Off (`0`) by default; a size such as `100` searches small pieces and returns their whole passage ("small-to-big") |

## Free API backup

On a machine with a GPU and an API key set, a switch in the sidebar lets each user choose between the local model (default, questions stay on the machine) and the API (faster).

1. Create a free account and a key at <https://console.groq.com/keys>.
2. Add `GROQ_API_KEY=your-key` to `app/.env` (or to the Streamlit Cloud secrets). Never commit it.

With `LLM_BACKEND=auto`, the API is used only when there is no GPU or when the local model fails. A slow GPU does not count as a failure: set `LLM_BACKEND=api` to always use the API.

**OpenRouter** also works, if Groq sign-up fails: set `LLM_API_BASE=https://openrouter.ai/api/v1`, `LLM_API_KEY` and `LLM_API_MODEL` (for example `nvidia/nemotron-3-ultra-550b-a55b:free`). Free models are capped at 50 requests a day without credits, can be overloaded, and the list changes. Check the data policy before real use. The limits and privacy notes below are about Groq.

**Limits** (Groq's published base limits, read in December 2026; check your account): 30 requests per minute, 1,000 per day, 8,000 tokens per minute and 200,000 tokens per day. A question uses roughly 3,000 tokens, so expect about **2 questions per minute and 70 per day**, shared by everyone using the key. This suits a demonstration, not a public launch. Groq lists the default model as a preview, so it could be withdrawn; `openai/gpt-oss-120b` is an alternative.

**Privacy:** through the API, the question and the retrieved passages are sent to Groq and stored data is located in the United States. Groq states that by default it does not retain data from inference requests, except logs kept up to 30 days for troubleshooting or suspected abuse; a zero-data-retention option is available in its Data Controls settings. The app tells users when an answer comes from the API. With the local model, nothing leaves the machine. For European hosting, [OVHcloud AI Endpoints](https://docs.ovhcloud.com/en/guides/public-cloud/ai-machine-learning/ai-endpoints-capabilities) offers an OpenAI-compatible API. Its anonymous access proved unreliable in a December 2026 test (most requests were refused for exceeding the rate limit), so do not count on it; it was not tested with a key.

## Add sources

```bash
python app/ingest.py             # PDFs and .txt files in app/data/
python app/ingest_web.py         # web pages listed in WEB_SOURCES
python app/ingest_web.py --url https://...
python app/indexing.py --rebuild # reset the index to the repository's stored texts
```

A ready-made copy of the index (`app/index_prebuilt/`) is used on first start. After changing the sources or the passage settings, rebuild it with `INDEX_PATH=app/index_prebuilt python app/indexing.py --rebuild` and commit it.

The index is local: after an ingestion, your collaborators do not receive the new passages automatically. Commit new files in `app/data/` or new URLs in `app/ingest_web.py`, and each person runs the ingestion. `--rebuild` discards local ingestions.

## Evaluation

```bash
python app/evaluate.py --misses                    # retrieval, 38 questions
python app/evaluate.py --set benchmark             # retrieval, 20 questions
python app/evaluate.py --set benchmark --answers   # also generate and check answers
python app/evaluate.py --set benchmark --judge     # also have the language model grade them
```

| File in `app/eval/` | Content |
|---|---|
| `benchmark.json` | 20 questions whose answer is in the documents, and 5 whose answer is not (ClemENS should say it does not know) |
| `test.json` | 20 + 5 further questions, written by an AI assistant after the settings were fixed, run once |
| `questions.json` | 38 answerable questions, from which the 20 were taken |

Retrieval scores use the answerable questions only: a passage counts when it comes from an expected source and contains the expected answer. With `--answers`, an answer is flagged when it lacks the expected text, or, for the 5 others, when it does not admit ignorance. These are pattern checks: **read the answers**, since a flagged answer can be right and a passing one can be wrong.

The questions were written from the documents and have not been reviewed by the services concerned. A reviewed golden set based on real student questions is still to be built (see `poc-next-steps.md`).

## Project layout

```text
app/
  main.py            Streamlit interface
  rag.py             prompt and answer
  retrieval.py       search and reranking
  llm.py             language model (local or server)
  indexing.py        text cleaning, passages, index
  config.py          settings
  ingest.py          PDF and text ingestion
  ingest_web.py      web page ingestion
  scrape_sources.py  discovery of ENS pages and PDFs
  evaluate.py        retrieval scores and answer checks
  eval/              test questions
  data/              source documents
  chroma_db/         stored texts (earlier database, read only)
  .env.example       settings to copy into .env
.streamlit/          interface theme and server settings
```

## Contributing

Work on a branch, never directly on `main`.

```bash
git switch main
git pull
git switch -c my-change
# edit, then
git add <files>
git commit -m "Describe the change"
git push -u origin my-change
```

Then open a pull request on GitHub, ask for a review and merge it. Never commit `.env` files or `app/index_db/`.

## Known limitations

- Several sources are dated and some pages cannot be scraped (JavaScript pages, intranet behind login). Check important answers against the source.
- A small language model can misread a passage or mix up two of them.
- Each question is answered on its own: the chatbot does not use the conversation history.
- Hosted deployment without a GPU (such as Streamlit Community Cloud) needs the API key and has not been tested with these models; memory may require disabling the reranker.
