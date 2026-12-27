[English](README.md) | [日本語](README.ja.md)

# paper-live-diagram (a paper reader)

**Live diagrams for the papers you read.** An agent skill (Codex, Claude Code, Antigravity, GitHub Copilot, Gemini CLI) that turns a paper PDF into one HTML page: the original text and a full translation paired paragraph by paragraph, the figures, and comments. If the paper and your request are in the same language, nothing is translated; otherwise the paper is translated into the language of your request. Comment on a sentence or drag over part of a figure, and the AI answers on the same page, with a schematic or an interactive diagram you can play with. The page is handed over live by default (an address (URL) plus the HTML file path): with the page open, your comment reaches the agent as you write it, and the answer appears without reloading.

![From a paper PDF and one request (an English paper asked in English, so no translation): the AI asks one button question about how familiar the reader is and states its settings once, the PDF comes out as this skill's HTML page (full text, figures, contents), the page already holds the AI's own questions (foundation questions first), the AI says the page is ready and answers them one by one on the open page, the reader selects a sentence and boxes part of a figure to comment, and the answers appear on the page with an interactive diagram whose slider is moved (the example paper, animated)](docs/flow-en.gif)

Version 0.4.0 (2026-12-23). **[Download the latest release](https://github.com/naito-kanato/paper-live-diagram/releases/latest/download/paper-live-diagram.zip)** (a work folder with the skill installed). Changes: [CHANGELOG.md](CHANGELOG.md) (in Japanese).

How to use: **[how_to_use.html](how_to_use.html)** (download it and open it in a browser; it is also in the zip; switch to English with the button at the top right).

> **The page follows the language of your request.** An English paper requested in English is made without a translation; a Japanese paper requested in English is translated into English; an English paper requested in Japanese is translated into Japanese. The page itself is labeled in Japanese or English (a request in another language gives English labels and a translation into that language). The instructions for the agent are written in Japanese.

## What it does

![The page opened live: the Japanese translation with the comment list open, showing one of the AI's foundation questions (how sure "real" is) and its answer with a schematic](docs/screenshot-answer-figure.png)

![An answer with typeset math and an interactive diagram with a play button and a time slider](docs/screenshot-interactive.png)

These pages are from the example in [examples/](examples/README.md): the first observation of gravitational waves (Abbott et al., *Phys. Rev. Lett.* **116**, 061102 (2016), CC BY 3.0), with the AI's 18 questions (3 of them foundation questions) and their answers.

### Try the example

In the folder where you cloned the repository, this line opens the example live (it copies the example to a temporary folder first, so the example in the repository is not changed):

```bash
python tools/try_sample.py
```

To stop, press Ctrl+C in that window.

### Features

- **Text, not retyping.** The text layer of the PDF is extracted by a script; the agent only writes small fixes (reading order, paragraph breaks, broken fractions). Scanned PDFs are read by OCR in a script too (Tesseract, or the OCR built into Windows; the same page always gives the same text), and the agent checks the equations and symbols the script marks against the page images. Misreadings that get no mark (a wrong voicing mark in Japanese, a dropped character) are caught by the agent that translates, or, when nothing is translated, by one read-through of the text; only what the page image confirms is fixed. After the review, a script lists what the fixes changed. Figures and display equations are cropped and embedded, so the page works offline.
- **One translation per paragraph.** Switch between the original and the translation (T key); each paragraph stays in the same place, and ⇄ shows one paragraph side by side. Scripts check the translation against the original (missing blocks, numbers, tags, length).
- **Same language, no translation.** At the start the agent asks you one question: how much the reader knows (beginner, some, expert; not asked when your request already says it, such as "for a beginner"). It shows up in the chat as buttons; in a tool without buttons, answer with the number. Then it states once, without waiting for a reply, what it will do: the paper's language, whether and into what it translates, the reader's level and how the page is opened (live or as a file).
- **AI questions, put in first.** After the page is built, one agent reads the paper with the reader's level in mind and lists what the reader must fill in on their own; a second agent reads only that list and names the few underlying questions that many of those stumbling points pass through (foundation questions). These go into the page as comments marked "AI question" ("AI question (foundation)" for a foundation question; hover over the label for a one-line explanation). A foundation question is always included; how many there are depends on the paper, up to a cap: the text without captions, equations, references and small print, counted in lines of 40 characters for Japanese, Chinese and Korean and 80 for other languages, gives one question per 15 lines, at most 20 (a limit, not a target). The agent first tells you the page is ready, then answers them one at a time; your own comments always go first. Answers to foundation questions carry sources, shown in a fold that starts closed.
- **Comments with answers.** Select text, click an equation, or drag over a figure (C key). The answers sit next to the comments in a sidebar, as short structured text with typeset math and, where it helps, a schematic (matplotlib) or an interactive diagram with sliders (JavaScript, a few kB each).
- **Live by default.** The agent gives you a live address (URL) and the HTML file path. With the page open at that address, a comment reaches the agent as you write it and the answer shows up on the page within a second or so. The server runs on this PC only. When the agent is not watching for comments, the page says so and gives you the line to send in the chat ("Answer my comments"), with a button to copy it. A page opened as a file is read only (comments and answers are shown). If the server cannot start (a sandbox, for example) or you ask for a file instead, the agent makes the page writable as a file: comments go through a folder in Downloads (`paper-live-diagram-comments`, this PC only).

## Install

With Node.js, run this line in the folder where you read papers. When asked, choose your agents and where to install (this folder or your personal folder). Run the same line again to update.

```bash
npx skills add naito-kanato/paper-live-diagram
```

It installs only `skills/paper-live-diagram/` of this repository (what the skill uses, plus the LICENSE); the videos and images, tests and examples are not installed.

Without Node.js, unzip the download at the top (a work folder with the skill installed) and, in your agent, open the folder where you can see `how_to_use.html` right away (if you open the folder above it, the agent does not find the skill and works without it). To add the skill to a folder of your own, put `.agents/skills/paper-live-diagram/` from the zip (the same as `skills/paper-live-diagram/` in this repository) where your agent looks for skills, keeping the name `paper-live-diagram` (some tools skip a skill whose folder name differs from its `name`).

| Agent | Project | Personal |
|---|---|---|
| Codex | `.agents/skills/paper-live-diagram/` | `~/.agents/skills/paper-live-diagram/` |
| Claude Code | `.claude/skills/paper-live-diagram/` | `~/.claude/skills/paper-live-diagram/` |
| Antigravity | `.agents/skills/paper-live-diagram/` | — |
| GitHub Copilot | `.github/skills/paper-live-diagram/` (VS Code also reads `.agents/skills/` and `.claude/skills/`) | `~/.copilot/skills/paper-live-diagram/` |
| Gemini CLI | `.gemini/skills/paper-live-diagram/` or `.agents/skills/paper-live-diagram/` | under `~/.gemini/skills/` or `~/.agents/skills/` |

**Codex:** copy `assets/codex/paper-live-diagram.rules` in the skill (the zip already has it in place) to `.codex/rules/` in the folder where you read papers (or `~/.codex/rules/`) and mark the folder as trusted. Only the live server, the live waiter and the headless browser check then run outside the sandbox without asking (inside the sandbox, localhost ports and the browser may be blocked).

Then ask, for example: "Make a readable HTML of paper.pdf" (an English paper in English: no translation), "Translate paper.pdf into English" or 「この論文を全文訳して」. To answer comments: "Answer my comments" or 「コメントに答えて」 ("Resume answering comments" works too). To answer live: "Answer live" or 「ライブで答えて」.

## Requirements

- Python 3.10+ and its packages (PyMuPDF, Pillow, matplotlib, numpy; see below)
- Edge or Chrome, to check interactive diagrams (headless) and to read the page
- Optional, for scanned PDFs without a text layer: Tesseract, or the OCR built into Windows (called from Windows PowerShell 5.1; needs the OCR language pack for the language you read). Without either, the agent reads the page images and transcribes them

### Installing the packages

In the folder where you read papers, make a virtual environment and install the packages into it (change the path of `requirements.txt` to where you put the skill; the example is the zip and Codex location). You can also ask the agent to install them.

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r .agents\skills\paper-live-diagram\requirements.txt
```

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r .agents/skills/paper-live-diagram/requirements.txt
```

You do not need to activate the virtual environment before starting the agent; the skill uses the Python in `.venv` of that folder by itself.
It also works if you skip the virtual environment and install into your usual Python with `pip install -r requirements.txt` (if there is no `.venv`, the skill uses your usual Python).

## How it works (for agents and developers)

You do not need this part to use the skill. The instructions for the agent call the stumbling points "holes" (穴), foundation questions "roots" (根), the live address "番地", and the comment files in the work folder, the copy inside the HTML and the Downloads folder "正本・写し・窓口".

- **A short entry, details on demand.** `SKILL.md` holds only what to make, the key ideas, the outline of the steps and a map of the reference files (about 80 lines). The agent reads just the section it needs with `guide.py <name> <section>`, asks `next_step.py` what is done and what to do next (from the files in the work folder), and runs `check_done.py` before handing the page over (settings, stale HTML, translation check, AI questions, answer figures, unanswered comments, live address). Fixes to the extracted text go into `edits.json`; the table of language cases is in `references/language.md`.
- **Live.** `live_server.py` serves the page on localhost only; comments are saved to the work folder as you write them; the agent waits with `live_wait.py` and answers with `answers_add.py`, and the answer shows up on the open page. The page shows "the AI is not watching" when there is an unanswered comment and neither a waiter nor an answer in progress.
- **Same steps in any agent.** The instructions are written in neutral words (【画像を見る】 "look at an image", 【並行して頼む】 "hand work to another agent", 【知らせを待つ】 "run in the background and wait for the notice"…), so the same steps work in any agent. `references/agents.md` in the skill maps them to each tool and says what to do when a tool is missing. In live mode, agents that are notified when a background command ends wait in the background; agents that are not start the server with `--detach` and repeat `live_wait.py --timeout` without sending it to the background.
- The script that draws answer figures finds the skill from the location written into the work folder (`next_step.py` writes it during the steps) and from the places in the install table (in the folders above the work folder and in your home folder), so it needs no setup (the full list of places is in `skills/paper-live-diagram/references/agents.md`).
- `python tools/make_starter.py` builds the same zip from the repository (the skill under both `.agents` and `.claude`, the Codex rules and the usage page `how_to_use.html`). `python tools/try_sample.py` opens the example live from a temporary copy.

### Tests

```bash
pip install -r skills/paper-live-diagram/requirements.txt pytest
python -m pytest -q
```

The tests build a small PDF, run it through extraction, checking and HTML building, start the live server on a local port (also with `--detach` and `--stop`), check that trying the example leaves the repository unchanged, that the instructions use neutral words, that `SKILL.md` stays short and every `guide.py <name> <section>` it points to exists, that `next_step.py` and `check_done.py` read the state of a work folder correctly and keep the order (settings, translation, page, AI questions, delivery, answers), that the language of the paper and of the request lead to the right translation, file names and labels (with no Japanese left on an English page), that the AI questions stop without a foundation question or with a place not found in the paper, that your comments are answered before the AI's, that an unreadable `answers.json` or comment export stops the scripts instead of being treated as empty, that the definitions shared by Python and JavaScript (figure colors and line widths, math commands) match, and check the interactive diagram helper (skipped if neither Edge nor Chrome is installed).

## License

[MIT](LICENSE).
